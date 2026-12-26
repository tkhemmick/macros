// Diagnostic only: compare the 48 independent TPCMON half-sector responses.
// Usage: root -l -b -q 'plot_tpc_epsilon_halfsector.C(72002)'
#include <TFile.h>
#include <TH1.h>
#include <TH2F.h>
#include <TH1D.h>
#include <TCanvas.h>
#include <TPad.h>
#include <TSystem.h>
#include <TStyle.h>
#include <TError.h>
#include <TString.h>
#include <array>
#include <vector>
#include <string>
#include <sstream>
#include <fstream>
#include <algorithm>
#include <memory>
#include <cmath>
#include <iostream>

namespace halfdiag {
std::vector<std::string> fields(const std::string& s) {
  std::vector<std::string> v; std::stringstream ss(s); std::string x;
  while(std::getline(ss,x,',')) { if(!x.empty() && x.back()=='\r') x.pop_back(); v.push_back(x); }
  return v;
}
int column(const std::vector<std::string>& h, const std::vector<std::string>& names) {
  for(const auto& name:names) for(size_t i=0;i<h.size();++i) if(h[i]==name) return int(i);
  return -1;
}
double median(std::vector<double> v) {
  if(v.empty()) return NAN;
  size_t m=v.size()/2;
  std::nth_element(v.begin(),v.begin()+m,v.end()); double r=v[m];
  if(v.size()%2==0) { std::nth_element(v.begin(),v.begin()+m-1,v.end()); r=(r+v[m-1])/2; }
  return r;
}
}

void plot_tpc_epsilon_halfsector_with_projections(int run=79513,
                                 const char* mapfile="tpc_electronics_with_cdb.csv",
                                 const char* directory="TPCMON") {
  using namespace halfdiag;
  TH1::AddDirectory(false);
  gSystem->mkdir("onlmon/pdf",true);
  gSystem->mkdir("onlmon/root",true);
  std::ifstream in(mapfile); std::string line;
  if(!in || !std::getline(in,line)) { Error("halfsector","Cannot read mapping CSV"); return; }
  auto h=fields(line);
  int ce=column(h,{"ebdc","EBDC"}), cs=column(h,{"server_id"});
  int cx=column(h,{"poms_x"}), cb=column(h,{"root_bin"});
  int cl=column(h,{"layer","cdb_layer"}), cside=column(h,{"side"});
  int cphi=column(h,{"phi","cdb_phi"});
  if((ce<0&&cs<0)||(cx<0&&cb<0)||cl<0||cphi<0) {
    Error("halfsector","Missing mapping CSV columns"); return;
  }
  std::array<std::array<int,6656>,24> layer,side,phiIndex;
  std::array<std::array<double,6656>,24> localPhi;
  for(auto& x:layer) x.fill(-1);
  for(auto& x:side) x.fill(-1);
  for(auto& x:phiIndex) x.fill(-1);
  while(std::getline(in,line)) {
    if(line.empty()) continue;
    auto f=fields(line);
    try {
      int e=ce>=0?std::stoi(f.at(ce)):std::stoi(f.at(cs))%24;
      int b=cx>=0?std::stoi(f.at(cx))+1:std::stoi(f.at(cb));
      int l=std::stoi(f.at(cl)); int s=cside>=0?std::stoi(f.at(cside)):(e<12?1:0);
      if(e<0||e>=24||b<1||b>6656||s<0||s>1||layer[e][b-1]>=0) {
        Error("halfsector","Invalid/duplicate mapping entry"); return;
      }
      layer[e][b-1]=l; side[e][b-1]=s; localPhi[e][b-1]=std::stod(f.at(cphi));
    } catch(...) { Error("halfsector","CSV parse error"); return; }
  }
  for(int e=0;e<24;++e) for(int l=7;l<=54;++l) {
    std::vector<std::pair<double,int>> pads;
    for(int b=0;b<6656;++b) if(layer[e][b]==l) pads.emplace_back(localPhi[e][b],b);
    int expected=l<=22?94:(l<=38?128:192);
    if(int(pads.size())!=expected) { Error("halfsector","EBDC %d layer %d mapping mismatch",e,l); return; }
    std::sort(pads.begin(),pads.end());
    for(int i=0;i<expected;++i) phiIndex[e][pads[i].second]=i;
  }

  // Keep both normalized histograms INDEPENDENT. Do not add them.
  std::array<std::array<std::unique_ptr<TH1>,2>,24> response;
  // 0: unassigned, 1: first TPCMON, 2: second TPCMON, 3: both (unexpected)
  std::array<std::array<unsigned char,26>,24> ownership{};
  double exposure[24][2]={{0}};
  for(int e=0;e<24;++e) {
    for(int k=0;k<2;++k) {
      int server=e+24*k;
      std::unique_ptr<TFile> f(TFile::Open(Form("%s/Run_%d-TPCMON_%d.root",directory,run,server)));
      if(!f||f->IsZombie()) { Error("halfsector","Cannot open TPCMON %d",server); return; }
      auto* p=dynamic_cast<TH1*>(f->Get("Channels_in_Packet"));
      auto* n=dynamic_cast<TH1*>(f->Get("Channels_Always"));
      if(!p||!n||p->GetNbinsX()!=6656) { Error("halfsector","Bad histograms TPCMON %d",server); return; }
      exposure[e][k]=n->GetBinContent(1);
      if(exposure[e][k]<=0) { Error("halfsector","Zero exposure TPCMON %d",server); return; }
      response[e][k].reset(dynamic_cast<TH1*>(p->Clone(Form("half_response_%02d",server))));
      response[e][k]->Scale(1./exposure[e][k]);
    }
    // Infer ownership by 256-channel FEE block, NOT individual nonzero bins.
    // Thus truly zero-response channels in an active FEE remain in the plots.
    for(int fee=0;fee<26;++fee) {
      double sum[2]={0,0};
      for(int k=0;k<2;++k)
        for(int b=fee*256+1;b<=(fee+1)*256;++b)
          sum[k]+=response[e][k]->GetBinContent(b);
      ownership[e][fee]=(sum[0]>0?1:0)|(sum[1]>0?2:0);
      if(ownership[e][fee]==0 || ownership[e][fee]==3)
        Warning("halfsector","EBDC %d FEE block %d ownership %d (zero/overlap)",e,fee,int(ownership[e][fee]));
    }
  }

  // Shared reference across all sectors on each side and each layer.
  // Only include channels belonging to a known half; preserve their zero counts.
  std::array<std::array<std::vector<double>,55>,2> values;
  for(int e=0;e<24;++e) for(int b=1;b<=6656;++b) {
    int l=layer[e][b-1],s=side[e][b-1];
    if(l<7||l>54||s<0||s>1) continue;
    int owner=ownership[e][(b-1)/256];
    if(owner==1||owner==2)
      values[s][l].push_back(response[e][owner==1?0:1]->GetBinContent(b));
  }
  double med[2][55]={{0}};
  for(int s=0;s<2;++s) for(int l=7;l<=54;++l) {
    med[s][l]=median(values[s][l]);
    if(!(med[s][l]>0)) { Error("halfsector","Nonpositive reference median: side %d layer %d",s,l); return; }
  }

  const int mc_sectors[12]={5,4,3,2,1,0,11,10,9,8,7,6};
  const char* sides[2]={"South","North"};
  std::array<std::array<std::array<std::unique_ptr<TH2F>,2>,12>,2> plots;
  for(int s=0;s<2;++s) for(int sec=0;sec<12;++sec) for(int k=0;k<2;++k) {
    int localE=(5-sec+12)%12;
    int e=localE+(s==0?12:0);
    int server=e+24*k;
    plots[s][sec][k].reset(new TH2F(
      Form("half_%s_sector%02d_tpcmon%02d",s==1?"north":"south",sec,server),
      Form("Run %d %s sector %d, TPCMON %d;Layer;Fractional response #epsilon",run,sides[s],sec,server),
      52,4.5,56.5,256,-0.2,3));
  }
  for(int e=0;e<24;++e) for(int b=1;b<=6656;++b) {
    int l=layer[e][b-1],s=side[e][b-1];
    if(l<7||l>54||s<0||s>1) continue;
    int nphi=l<=22?94:(l<=38?128:192);
    int idx=phiIndex[e][b-1];
    if(idx<2||idx>=nphi-2) continue; // original SAFE definition
    int owner=ownership[e][(b-1)/256];
    if(owner!=1&&owner!=2) continue;
    int k=owner==1?0:1,sec=mc_sectors[e%12];
    double ep=response[e][k]->GetBinContent(b)/med[s][l];
    if(std::isfinite(ep)) plots[s][sec][k]->Fill(l,ep);
  }

  TString pdf=Form("onlmon/pdf/tpc_epsilon_halfsector_%d.pdf",run);
  TCanvas canvas("c_halfsector","TPC half-sector comparison",1800,1250);
  canvas.Divide(4,3);
  canvas.Print(pdf+"[");
  for(int s=1;s>=0;--s) for(int k=0;k<2;++k) {
    for(int sec=0;sec<12;++sec) {
      canvas.cd(sec+1);
      gPad->SetLogz(true); gPad->SetRightMargin(.13);
      auto* hist=plots[s][sec][k].get();
      hist->SetMinimum(1); hist->Draw("COLZ");
    }
    canvas.Print(pdf);
  }
  // Four additional pages: epsilon (Y-axis) projections of the same
  // half-sector spectra, with exactly the same SAFE-pad selections.
  // Keep the original normalization untouched; these are diagnostics only.
  std::array<std::array<std::array<std::unique_ptr<TH1D>,2>,12>,2> projections;
  for(int s=1;s>=0;--s) for(int k=0;k<2;++k) {
    for(int sec=0;sec<12;++sec) {
      canvas.cd(sec+1);
      gPad->SetLogz(false);
      gPad->SetLogy(false);
      gPad->SetRightMargin(.08);
      auto* source=plots[s][sec][k].get();
      projections[s][sec][k].reset(source->ProjectionY(
        Form("proj_%s_sector%02d_tpcmon%02d",s==1?"north":"south",sec,
             (5-sec+12)%12+(s==0?12:0)+24*k),1,source->GetNbinsX()));
      auto* proj=projections[s][sec][k].get();
      proj->SetTitle(Form("Run %d %s sector %d, TPCMON %d;Fractional response #epsilon;SAFE pads",
                          run,sides[s],sec,(5-sec+12)%12+(s==0?12:0)+24*k));
      proj->SetLineWidth(2);
      proj->Draw("HIST");
    }
    canvas.Print(pdf);
  }
  canvas.Print(pdf+"]");
  TFile out(Form("onlmon/root/tpc_epsilon_halfsector_%d.root",run),"RECREATE");
  for(auto& bySide:plots) for(auto& bySector:bySide) for(auto& hist:bySector) hist->Write();
  for(auto& bySide:projections) for(auto& bySector:bySide) for(auto& hist:bySector) hist->Write();
  out.Close();
  std::cout<<"Wrote "<<pdf<<" (8 pages) and independent half-sector ROOT histograms/projections.\n";
  std::cout<<"Pages 1-4: epsilon vs layer; pages 5-8: epsilon projections.\n";
  std::cout<<"Within each group: North first half, North second half, South first half, South second half.\n";
}
