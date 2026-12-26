// Run from deadarea: root -l -b -q 'plot_tpc_dead_xy.C(79513)'
// Requires the standard sPHENIX offline environment (TpcMap / libtpc).
#include <tpc/TpcMap.h>
#include <TFile.h>
#include <TTree.h>
#include <TCanvas.h>
#include <TH2I.h>
#include <TStyle.h>
#include <TSystem.h>
#include <TError.h>
#include <TPad.h>
#include <TString.h>
#include <TMath.h>
#include <tuple>
#include <stdexcept>
#include <cmath>
#include <fstream>
#include <iostream>
#include <map>
#include <set>
#include <sstream>
#include <string>
#include <vector>
#include <memory>
#include <algorithm>

namespace deadxy {
using Row=std::map<std::string,std::string>;
std::vector<std::string> split(const std::string &s){
 std::stringstream ss(s);std::string v;std::vector<std::string> out;
 while(std::getline(ss,v,',')){if(!v.empty()&&v.back()=='\r')v.pop_back();out.push_back(v);}return out;
}
std::vector<Row> readcsv(const std::string &path){
 std::ifstream in(path);if(!in)throw std::runtime_error("Cannot open "+path);
 std::string line;std::getline(in,line);auto header=split(line);std::vector<Row> rows;
 while(std::getline(in,line)){if(line.empty())continue;auto vals=split(line);if(vals.size()!=header.size())throw std::runtime_error("Malformed CSV: "+path);Row r;for(size_t i=0;i<header.size();++i)r[header[i]]=vals[i];rows.push_back(std::move(r));}
 return rows;
}
int val(const Row &r,const char *key){auto it=r.find(key);if(it==r.end())throw std::runtime_error(std::string("Missing column ")+key);return std::stoi(it->second);}
double real(const Row &r,const char *key){return std::stod(r.at(key));}
std::string findcsv(const std::string &name){
 if(!gSystem->AccessPathName(("onlmon/csv/"+name).c_str()))return "onlmon/csv/"+name;
 if(!gSystem->AccessPathName(name.c_str()))return name;
 throw std::runtime_error("Missing "+name+" (looked in onlmon/csv and current directory)");
}
std::string findroot(const std::string &name){
 if(!gSystem->AccessPathName(("onlmon/root/"+name).c_str()))return "onlmon/root/"+name;
 if(!gSystem->AccessPathName(name.c_str()))return name;
 throw std::runtime_error("Missing "+name+" (looked in onlmon/root and current directory)");
}
struct Pad {int e,bin,side,sector,layer,fee,channel,sampa,phiIndex,region,hv;double epsilon,x,y;};
}
void plot_tpc_dead_xy(int run=79513){
 using namespace deadxy;
 try {
 gSystem->mkdir("onlmon/pdf",true);
 // Match Charles's TpcMon constructor and TpcMon.cc geometry conventions.
 TpcMap M;
 M.setMapNames("AutoPad-R1-RevA.sch.ChannelMapping.csv",
               "AutoPad-R2-RevA-Pads.sch.ChannelMapping.csv",
               "AutoPad-R3-RevA.sch.ChannelMapping.csv");
 auto mapping=readcsv("tpc_electronics_with_cdb.csv");
 std::map<std::pair<int,int>,Row> lookup;
 for(auto &r:mapping)lookup[{val(r,"ebdc"),val(r,"root_bin")}]=std::move(r);
 // The CSV has 6656 bins per EBDC (6624 tracking pads + 32 antenna channels).
 if(lookup.size()!=24*6656)throw std::runtime_error(Form("Unexpected electronics map row count: %zu",lookup.size()));
 // Existing decisions from the previously validated run-by-run classification.
 std::set<std::tuple<int,int,int>> deadHV; // side, offline sector, zero-based stripe index
 for(const auto &r:readcsv(findcsv(Form("tpc_hv_mask_%d.csv",run))))
  if(val(r,"masked"))deadHV.insert({val(r,"side"),val(r,"sector"),val(r,"hv_bin")-1});
 std::set<std::pair<int,int>> deadFEE; // ebdc, raw FEE
 for(const auto &r:readcsv(findcsv(Form("tpc_fee_fraction_%d.csv",run)))){
  const int n=val(r,"eligible_pads");
  if(n>0 && double(val(r,"bad_eligible"))/n>0.95)
   deadFEE.insert({val(r,"ebdc"),val(r,"raw_fee")});
 }
 std::set<std::tuple<int,int,int,int,int>> deadSAMPA; // side,sector,region,raw fee,sampa
 for(const auto &r:readcsv(findcsv(Form("tpc_dead_sampa_%d.csv",run))))
  if(val(r,"dead"))deadSAMPA.insert({val(r,"side"),val(r,"sector"),val(r,"region"),val(r,"raw_fee"),val(r,"sampa")});
 std::unique_ptr<TFile> input(TFile::Open(findroot(Form("tpc_epsilon_%d.root",run)).c_str()));
 if(!input||input->IsZombie())throw std::runtime_error("Cannot open epsilon ROOT file");
 auto *tree=dynamic_cast<TTree*>(input->Get("channels"));
 if(!tree)throw std::runtime_error("Missing channels TTree");
 int side,ebdc,sector,root_bin,layer,phiIndex,category;
 float epsilon;
 tree->SetBranchAddress("side",&side);tree->SetBranchAddress("ebdc",&ebdc);
 tree->SetBranchAddress("sector",&sector);tree->SetBranchAddress("root_bin",&root_bin);
 tree->SetBranchAddress("layer",&layer);tree->SetBranchAddress("phiIndex",&phiIndex);
 tree->SetBranchAddress("category",&category);tree->SetBranchAddress("epsilon",&epsilon);
 const char *titles[]={"Dead HV stripes","Dead FEEs","Dead SAMPAs (live parent FEE)","Unassigned low-response pads (WTF)"};
 const char *names[]={"HV","FEE","SAMPA","WTF"};
 std::unique_ptr<TH2I> h[2][4];long long count[2][4]={{0}};
 for(int s=0;s<2;++s)for(int k=0;k<4;++k){
  h[s][k].reset(new TH2I(Form("xy_%s_%s",s?"north":"south",names[k]),
   Form("%s;X [mm];Y [mm]",titles[k]),800,-800,800,800,-800,800));
  h[s][k]->SetDirectory(nullptr);
 }
 const int n=tree->GetEntries();int invalid=0;double maxPhiDiff=0;
 for(int i=0;i<n;++i){
  tree->GetEntry(i);
  auto it=lookup.find({ebdc,root_bin});if(it==lookup.end()){++invalid;continue;}
  const Row &r=it->second;
  const int rawFee=val(r,"fee"),feeM=val(r,"fee_m"),channel=val(r,"fee_channel");
  const int chip=val(r,"sampa"),region=layer<=22?1:(layer<=38?2:3);
  // Verify the mapping agrees with the epsilon tree, including sector numbering.
  if(val(r,"side")!=side || val(r,"sector")!=sector || val(r,"layer")!=layer)
   throw std::runtime_error(Form("CSV/tree mismatch at EBDC %d bin %d",ebdc,root_bin));
  const double R=M.getR(feeM,channel),localPhi=M.getPhi(feeM,channel);
  if(!std::isfinite(R)||!std::isfinite(localPhi)||R<200||R>800)
   throw std::runtime_error(Form("Invalid TpcMap geometry EBDC %d bin %d: R=%g phi=%g; check CALIBRATIONROOT",ebdc,root_bin,R,localPhi));
  // Charles's actual TpcMon.cc: north = serverid 0..11, south = 12..23.
  const double phi=localPhi+(ebdc<12?ebdc:(18-ebdc))*TMath::Pi()/6.;
  const double x=R*std::cos(phi),y=R*std::sin(phi);
  const int hv=layer<=22?(layer-7)/2:(layer<=38?8+layer-23:24+2*(layer-39)+(phiIndex>=96));
  const bool isHV=deadHV.count({side,sector,hv});
  const bool isFEE=deadFEE.count({ebdc,rawFee});
  const bool isSAMPA=!isFEE && deadSAMPA.count({side,sector,region,rawFee,chip});
  const bool isWTF=!isHV&&!isFEE&&!isSAMPA&&std::isfinite(epsilon)&&epsilon<0.20;
  const bool flags[]={isHV,isFEE,isSAMPA,isWTF};
  for(int k=0;k<4;++k)if(flags[k]){h[side][k]->Fill(x,y);++count[side][k];}
 }
 if(invalid)throw std::runtime_error(Form("Missing %d channel mappings",invalid));
 gStyle->SetOptStat(0);gStyle->SetPalette(kBird);
 TCanvas c("c_dead_xy","Dead TPC pad maps",1600,1600);c.Divide(2,2);
 const std::string pdf=Form("onlmon/pdf/tpc_dead_xy_%d.pdf",run);
 c.Print((pdf+"[").c_str());
 for(int s=1;s>=0;--s){
  for(int k=0;k<4;++k){
   c.cd(k+1);gPad->SetRightMargin(.09);gPad->SetLeftMargin(.10);
   gPad->SetTopMargin(.11);gPad->SetBottomMargin(.10);
   auto *p=h[s][k].get();p->SetTitle(Form("Run %d %s: %s (%lld pads)",run,s?"NORTH":"SOUTH",titles[k],count[s][k]));
   p->SetMinimum(0.5);p->SetMaximum(2.);p->Draw("COL");
   p->GetXaxis()->SetRangeUser(-800,800);p->GetYaxis()->SetRangeUser(-800,800);
  }
  c.Print(pdf.c_str());
 }
 c.Print((pdf+"]").c_str());
 std::cout<<"Wrote "<<pdf<<"\n";
 for(int s=1;s>=0;--s){std::cout<<(s?"NORTH":"SOUTH")<<": ";for(int k=0;k<4;++k)std::cout<<names[k]<<"="<<count[s][k]<<" ";std::cout<<"\n";}
 }catch(const std::exception &e){Error("plot_tpc_dead_xy","%s",e.what());}
}
