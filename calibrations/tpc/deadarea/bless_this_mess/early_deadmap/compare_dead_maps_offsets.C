#include <TFile.h>
#include <TTree.h>
#include <TH2I.h>
#include <TCanvas.h>
#include <TStyle.h>
#include <TROOT.h>
#include <array>
#include <map>
#include <set>
#include <tuple>
#include <fstream>
#include <sstream>
#include <iostream>
#include <iomanip>
#include <stdexcept>
#include <vector>
#include <string>

void compare_dead_maps_offsets(int run=79513)
{
  using Key=std::tuple<int,int,int,int>; // side,sector,layer,pad
  using Local=std::tuple<int,int,int,int>;
  auto require=[](bool ok,const char* msg){if(!ok) throw std::runtime_error(msg);};
  auto region=[](int l){return l<23?0:l<39?1:2;};
  const int np[3]={94,128,192};
  const char* names[4]={"HV","FEE","SAMPA","WTF"};
  std::string r=std::to_string(run);
  std::string path="/sphenix/user/igoel/TPC_fee/work/pp_data/map/dead_channels_"+r+".root";
  TFile f(path.c_str(),"READ"); require(!f.IsZombie(),"Cannot open reference ROOT file");
  auto t=dynamic_cast<TTree*>(f.Get("Multiple")); auto s=dynamic_cast<TTree*>(f.Get("Single"));
  require(t&&s,"Missing CDB trees");
  int side,sec,layer,pad,total;
  require(s->SetBranchAddress("ITotalDeadChannels",&total)>=0,"Missing total");
  require(s->GetEntries()==1 && s->GetEntry(0)>0,"Invalid Single tree");
  require(t->GetEntries()==total,"Reference count mismatch");
  require(t->SetBranchAddress("Iside",&side)>=0 && t->SetBranchAddress("Isector",&sec)>=0 && t->SetBranchAddress("Ilayer",&layer)>=0 && t->SetBranchAddress("Ipad",&pad)>=0,"Missing address branch");
  std::set<Key> ref[2][3];
  int rejected=0;
  for(Long64_t i=0;i<t->GetEntries();++i){
    require(t->GetEntry(i)>0,"Reference read failed");
    require(side>=0&&side<2&&sec>=0&&sec<12&&layer>=7&&layer<=54,"Invalid reference address");
    int g=region(layer),n=np[g];
    if(pad<sec*n || pad>=(sec+1)*n){ ++rejected; continue; }
    require(ref[side][g].emplace(side,sec,layer,pad).second,"Duplicate reference address");
  }
  std::ifstream in("onlmon/csv/tpc_dead_channels_"+r+".csv"); require(bool(in),"Cannot open our CSV");
  std::string line; std::getline(in,line);
  require(line.find("run,side,sector,ebdc,root_bin,layer,phi_index,local_phi,raw_fee,fee_channel,sampa,region,hv_stripe_bin,safe,classification,response,epsilon")==0,"Unexpected CSV header");
  std::map<Local,int> ours[2][3]; std::set<std::pair<int,int>> electronics;
  int rows=0;
  while(std::getline(in,line)){
    if(line.empty()) continue;
    std::stringstream ss(line); std::vector<std::string> v; std::string field;
    while(std::getline(ss,field,',')) v.push_back(field);
    require(v.size()==17,"Malformed CSV row");
    require(std::stoi(v[0])==run,"Wrong run in CSV");
    side=std::stoi(v[1]);sec=std::stoi(v[2]);layer=std::stoi(v[5]);int local=std::stoi(v[6]);
    require(side>=0&&side<2&&sec>=0&&sec<12&&layer>=7&&layer<=54,"Invalid CSV address");
    int g=region(layer); require(local>=0&&local<np[g],"Invalid local pad");
    int c=0;while(c<4&&v[14]!=names[c])++c;require(c<4,"Unknown classification");
    require(ours[side][g].emplace(Local(side,sec,layer,local),c).second,"Duplicate logical address");
    require(electronics.emplace(std::stoi(v[3]),std::stoi(v[4])).second,"Duplicate electronics address");++rows;
  }
  std::cout<<"Run "<<run<<": reference="<<total<<", rejected="<<rejected<<", valid="<<total-rejected<<", ours="<<rows<<"\n";
  std::cout<<"side region offset ref ours_valid outside common ref_only ours_only neither HV FEE SAMPA WTF ref_overlap_pct\n";
  gROOT->SetBatch(kTRUE); gStyle->SetOptStat(0);
  TCanvas canvas("comparison","comparison",1500,900);canvas.Divide(3,2);
  std::string pdf="dead_map_offsets_"+r+".pdf";
  canvas.Print((pdf+"[").c_str());
  for(int delta=-1;delta<=1;++delta){
    int sumCommon=0,sumRef=0,sumOutside=0;
    std::vector<TH2I*> plots;
    for(int a=0;a<2;++a)for(int g=0;g<3;++g){
      int n=np[g],lo=7+16*g, common=0,counts[4]={},outside=0;
      std::map<Key,int> mapped;
      for(const auto& p:ours[a][g]){
        int b,k,l,j;std::tie(b,k,l,j)=p.first;
        int local=n-1-j+delta;
        if(local<0 || local>=n){++outside;continue;}
        Key key(b,k,l,k*n+local);mapped.emplace(key,p.second);
        if(ref[a][g].count(key)){++common;++counts[p.second];}
      }
      int nr=ref[a][g].size(),no=mapped.size();
      sumCommon+=common;sumRef+=nr;sumOutside+=outside;
      std::cout<<a<<" R"<<g+1<<" "<<delta<<" "<<nr<<" "<<no<<" "<<outside<<" "<<common<<" "<<nr-common<<" "<<no-common<<" "<<12*16*n-nr-no+common;
      for(int c:counts)std::cout<<" "<<c;
      std::cout<<" "<<std::fixed<<std::setprecision(2)<<(nr?100.0*common/nr:-1.0)<<"\n";
      std::string name="h_"+std::to_string(delta+1)+"_"+std::to_string(a)+"_"+std::to_string(g);
      std::string title="Side "+std::to_string(a)+" R"+std::to_string(g+1)+" reverse offset "+std::to_string(delta)+";Global pad;Layer";
      auto h=new TH2I(name.c_str(),title.c_str(),12*n,-0.5,12*n-0.5,16,lo-0.5,lo+15.5);h->SetDirectory(nullptr);plots.push_back(h);
      for(const auto& k:ref[a][g])h->SetBinContent(std::get<3>(k)+1,std::get<2>(k)-lo+1,1);
      for(const auto& p:mapped){const auto& k=p.first;h->SetBinContent(std::get<3>(k)+1,std::get<2>(k)-lo+1,ref[a][g].count(k)?3:2);}
      h->SetMinimum(0);h->SetMaximum(3);h->SetContour(4);
      canvas.cd(a*3+g+1);h->Draw("COLZ");
    }
    std::cout<<"TOTAL offset="<<delta<<" common="<<sumCommon<<" ref="<<sumRef<<" outside="<<sumOutside<<" recovery_pct="<<(sumRef?100.0*sumCommon/sumRef:-1.0)<<"\n";
    canvas.Print(pdf.c_str());canvas.Clear();canvas.Divide(3,2);for(auto h:plots)delete h;
  }
  canvas.Print((pdf+"]").c_str());
  std::cout<<"Plot codes: 0 neither, 1 Ishan only, 2 ours only, 3 both. PDF: "<<pdf<<"\n";
}
