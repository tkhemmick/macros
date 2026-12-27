#include <TCanvas.h>
#include <TH2I.h>
#include <TStyle.h>
#include <TString.h>
#include <fstream>
#include <sstream>
#include <iostream>
#include <set>
#include <tuple>
#include <algorithm>
#include <stdexcept>
#include <string>

void Analyze_TpcDiscrepancyGeometry(
 const char* file79512="TpcHitPrunerAnalysis_79512_SafeDiscrepancies.txt",
 const char* file79513="TpcHitPrunerAnalysis_v3_SafeDiscrepancies.txt",
 const char* output="TpcDiscrepancyGeometry")
{
 const char* files[]={file79512,file79513};
 const int runs[]={79512,79513}, regions[]={1,3};
 const int lo[]={3,160}, hi[]={15,175};
 const int firstLayer[]={7,39}, lastLayer[]={22,54};
 TH2I* h[3][2][2]={};
 gStyle->SetOptStat(0);
 for(int r=0;r<2;++r) for(int m=0;m<2;++m){
   TString title=Form("Run %d, Side 1 R%d, pads %d-%d",runs[r],regions[m],lo[m],hi[m]);
   int n=hi[m]-lo[m]+1;
   h[0][r][m]=new TH2I(Form("geoSL_%d_%d",r,m),title+";Layer;Sector;Channels",16,firstLayer[m]-.5,lastLayer[m]+.5,12,-.5,11.5);
   h[1][r][m]=new TH2I(Form("geoPS_%d_%d",r,m),title+";Local pad;Sector;Channels",n,lo[m]-.5,hi[m]+.5,12,-.5,11.5);
   h[2][r][m]=new TH2I(Form("geoPL_%d_%d",r,m),title+";Local pad;Layer;Channels",n,lo[m]-.5,hi[m]+.5,16,firstLayer[m]-.5,lastLayer[m]+.5);
   for(int v=0;v<3;++v) h[v][r][m]->SetDirectory(nullptr);
 }
 for(int r=0;r<2;++r){
   std::ifstream in(files[r]); if(!in) throw std::runtime_error(std::string("Cannot open ")+files[r]);
   std::string line; bool header=false; int counts[2][12]={};
   std::set<std::tuple<int,int,int,int>> seen;
   while(std::getline(in,line)){
     if(line.find("shift type side sector region layer targetGlobal targetLocal ")==0){header=true;continue;}
     if(!header) continue;
     std::istringstream s(line); int shift,side,sector,region,layer,global,local; char type;
     if(!(s>>shift>>type>>side>>sector>>region>>layer>>global>>local)) continue;
     if(shift!=0 || type!='B' || side!=1) continue;
     int m=region==1?0:region==3?1:-1;
     if(m<0 || local<lo[m] || local>hi[m]) continue;
     if(sector<0 || sector>=12 || layer<firstLayer[m] || layer>lastLayer[m]) throw std::runtime_error("Invalid channel address");
     if(!seen.emplace(region,sector,layer,local).second) throw std::runtime_error("Duplicate channel");
     ++counts[m][sector];
     h[0][r][m]->Fill(layer,sector); h[1][r][m]->Fill(local,sector); h[2][r][m]->Fill(local,layer);
   }
   if(!header) throw std::runtime_error("Missing discrepancy header");
   for(int m=0;m<2;++m){
     std::cout<<"Run "<<runs[r]<<" R"<<regions[m]<<" selected channels by sector:";
     for(int sec=0;sec<12;++sec) std::cout<<" "<<sec<<":"<<counts[m][sec];
     std::cout<<" total="<<h[0][r][m]->GetEntries()<<std::endl;
   }
 }
 const char* names[]={"SectorLayer","PadSector","PadLayer"};
 for(int v=0;v<3;++v){
   auto* c=new TCanvas(Form("cGeo%d",v),names[v],1400,1000); c->Divide(2,2);
   double maximum=1;
   for(int r=0;r<2;++r) for(int m=0;m<2;++m) maximum=std::max(maximum,h[v][r][m]->GetMaximum());
   for(int r=0;r<2;++r) for(int m=0;m<2;++m){
     c->cd(2*m+r+1); gPad->SetRightMargin(.15); gPad->SetLeftMargin(.12);
     h[v][r][m]->SetMinimum(0); h[v][r][m]->SetMaximum(maximum);
     h[v][r][m]->GetXaxis()->SetNdivisions(h[v][r][m]->GetNbinsX(),false);
     h[v][r][m]->GetYaxis()->SetNdivisions(h[v][r][m]->GetNbinsY(),false);
     h[v][r][m]->Draw("COLZ");
   }
   c->SaveAs(Form("%s_%s.png",output,names[v]));
 }
}
