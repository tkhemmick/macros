// root -l -b -q 'check_tpc_hv_safe.C(79512)'
// Diagnostic only: does NOT change any dead-channel masks.
#include <TFile.h>
#include <TTree.h>
#include <TError.h>
#include <TString.h>
#include <TSystem.h>
#include <cmath>
#include <fstream>
#include <iostream>
#include <iomanip>
#include <string>

void check_tpc_hv_safe(int run=79512) {
  TString input=Form("onlmon/root/tpc_epsilon_%d.root",run);
  if(gSystem->AccessPathName(input))input=Form("tpc_epsilon_%d.root",run);
  TFile file(input,"READ");
  if(file.IsZombie()){Error("check_tpc_hv_safe","Cannot open %s",input.Data());return;}
  TTree* t=nullptr;file.GetObject("channels",t);
  if(!t){Error("check_tpc_hv_safe","Missing channels tree");return;}
  int side,sector,layer,phiIndex,category;
  float epsilon;
  t->SetBranchAddress("side",&side);
  t->SetBranchAddress("sector",&sector);
  t->SetBranchAddress("layer",&layer);
  t->SetBranchAddress("phiIndex",&phiIndex);
  t->SetBranchAddress("category",&category);
  t->SetBranchAddress("epsilon",&epsilon);
  struct Counts {int n=0,bad=0,nsafe=0,badsafe=0;};
  Counts c[2][12][56];
  for(Long64_t i=0;i<t->GetEntries();++i){
    t->GetEntry(i);
    if(side<0||side>1||sector<0||sector>=12||layer<7||layer>54)continue;
    int hv=(layer<=22?(layer-7)/2:(layer<=38?8+layer-23:24+2*(layer-39)+(phiIndex>=96)));
    auto &v=c[side][sector][hv];
    ++v.n;
    bool bad=std::isfinite(epsilon)&&epsilon<0.20;
    if(bad)++v.bad;
    if(category==1){++v.nsafe;if(bad)++v.badsafe;}
  }
  gSystem->mkdir("onlmon/csv",true);
  TString output=Form("onlmon/csv/tpc_hv_safe_comparison_%d.csv",run);
  std::ofstream out(output.Data());
  if(!out){Error("check_tpc_hv_safe","Cannot write %s",output.Data());return;}
  out<<"run,side,sector,hv_bin,region,stripe,half,n_all,bad_all,f_all,n_safe,bad_safe,f_safe,delta,mask_all_95,mask_safe_95\n";
  std::cout<<"Run "<<run<<" HV comparison: all pads vs safe pads (epsilon < 0.20)\n";
  std::cout<<"  Showing south sector 10 R1, and south sectors 2 and 11 (all stripes >= 0.70)\n";
  std::cout<<"side sector stripe    all       safe      delta     n_safe\n";
  for(int s=0;s<2;++s)for(int sec=0;sec<12;++sec)for(int j=0;j<56;++j){
    auto &v=c[s][sec][j];
    int region=j<8?1:(j<24?2:3);
    int stripe=j<8?j+1:(j<24?j-7:(j-24)/2+1);
    char half=j<24?'-':(j%2?'b':'a');
    double a=v.n?double(v.bad)/v.n:0;
    double b=v.nsafe?double(v.badsafe)/v.nsafe:0;
    out<<run<<','<<s<<','<<sec<<','<<j+1<<','<<region<<','<<stripe<<','<<half<<','
       <<v.n<<','<<v.bad<<','<<a<<','<<v.nsafe<<','<<v.badsafe<<','<<b<<','<<b-a<<','
       <<int(v.n>0&&a>0.95)<<','<<int(v.nsafe>0&&b>0.95)<<'\n';
    if(s==0 && ((sec==10&&region==1)||((sec==2||sec==11)&&(a>=0.70||b>=0.70)))){
      std::cout<<std::setw(4)<<s<<std::setw(7)<<sec<<" R"<<region<<"-"<<stripe;
      if(region==3)std::cout<<half; else std::cout<<' ';
      std::cout<<"  "<<std::fixed<<std::setprecision(3)<<a<<"     "<<b
               <<"     "<<std::showpos<<b-a<<std::noshowpos<<"      "<<v.nsafe<<'\n';
    }
  }
  std::cout<<"Wrote "<<output<<" (no masks changed)\n";
}
