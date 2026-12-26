// root -l -b -q 'count_tpc_wtf_persistence.C()'
#include <TFile.h>
#include <TTree.h>
#include <TSystem.h>
#include <TString.h>
#include <TError.h>
#include <cmath>
#include <fstream>
#include <iostream>
#include <map>
#include <set>
#include <tuple>
#include <vector>
#include <string>
#include <sstream>
#include <memory>
#include <stdexcept>
namespace wtfpersist {
using Row=std::map<std::string,std::string>;
std::vector<std::string> split(const std::string &s){std::stringstream ss(s);std::string v;std::vector<std::string> a;while(std::getline(ss,v,',')){if(!v.empty()&&v.back()=='\r')v.pop_back();a.push_back(v);}return a;}
std::vector<Row> readcsv(const std::string &p){std::ifstream f(p);if(!f)throw std::runtime_error("Cannot open "+p);std::string l;std::getline(f,l);auto h=split(l);std::vector<Row> a;while(std::getline(f,l)){if(l.empty())continue;auto v=split(l);if(v.size()!=h.size())throw std::runtime_error("Malformed CSV "+p);Row r;for(size_t j=0;j<h.size();++j)r[h[j]]=v[j];a.push_back(std::move(r));}return a;}
int iv(const Row &r,const char *k){return std::stoi(r.at(k));}
std::string locate(const std::string &name,const char *sub){std::string p=std::string("onlmon/")+sub+"/"+name;if(!gSystem->AccessPathName(p.c_str()))return p;if(!gSystem->AccessPathName(name.c_str()))return name;throw std::runtime_error("Missing "+name);}
struct PadInfo {int side=-1,sector=-1,layer=-1,category=-1;unsigned mask=0; int severity[3]={0,0,0};};
}
void count_tpc_wtf_severity_persistence(){
 using namespace wtfpersist;
 try {
 const int runs[3]={79512,79513,79514};
 // Electronic identity: (EBDC, ROOT histogram bin).
 std::map<std::pair<int,int>,Row> electronics;
 for(auto &r:readcsv(locate("tpc_electronics_with_cdb.csv","csv")))electronics[{iv(r,"ebdc"),iv(r,"root_bin")}]=std::move(r);
 std::map<std::pair<int,int>,PadInfo> pads;
 long long perrun[3][2]={{0}};
 for(int ir=0;ir<3;++ir){
  int run=runs[ir];
  std::set<std::tuple<int,int,int>> hv;
  for(const auto &r:readcsv(locate(Form("tpc_hv_mask_%d.csv",run),"csv")))if(iv(r,"masked"))hv.insert({iv(r,"side"),iv(r,"sector"),iv(r,"hv_bin")-1});
  std::set<std::pair<int,int>> fee;
  for(const auto &r:readcsv(locate(Form("tpc_fee_fraction_%d.csv",run),"csv"))){int n=iv(r,"eligible_pads");if(n>0&&double(iv(r,"bad_eligible"))/n>0.95)fee.insert({iv(r,"ebdc"),iv(r,"raw_fee")});}
  std::set<std::tuple<int,int,int,int,int>> sampa;
  for(const auto &r:readcsv(locate(Form("tpc_dead_sampa_%d.csv",run),"csv")))if(iv(r,"dead"))sampa.insert({iv(r,"side"),iv(r,"sector"),iv(r,"region"),iv(r,"raw_fee"),iv(r,"sampa")});
  std::unique_ptr<TFile> file(TFile::Open(locate(Form("tpc_epsilon_%d.root",run),"root").c_str()));
  if(!file||file->IsZombie())throw std::runtime_error("Cannot open epsilon ROOT file");
  auto *t=dynamic_cast<TTree*>(file->Get("channels"));if(!t)throw std::runtime_error("Missing channels tree");
  int side,ebdc,sector,root_bin,layer,phiIndex,category;float epsilon;
  t->SetBranchAddress("side",&side);t->SetBranchAddress("ebdc",&ebdc);t->SetBranchAddress("sector",&sector);t->SetBranchAddress("root_bin",&root_bin);t->SetBranchAddress("layer",&layer);t->SetBranchAddress("phiIndex",&phiIndex);t->SetBranchAddress("category",&category);t->SetBranchAddress("epsilon",&epsilon);
  for(Long64_t i=0;i<t->GetEntries();++i){
   t->GetEntry(i);
   auto key=std::make_pair(ebdc,root_bin);
   auto e=electronics.find(key);if(e==electronics.end())throw std::runtime_error(Form("Missing electronics mapping for EBDC %d bin %d",ebdc,root_bin));
   const Row &r=e->second;
   if(iv(r,"side")!=side||iv(r,"sector")!=sector||iv(r,"layer")!=layer)throw std::runtime_error("Electronics/tree geometry mismatch");
   auto &p=pads[key];if(p.side!=-1&&(p.side!=side||p.sector!=sector||p.layer!=layer||p.category!=category))throw std::runtime_error("Channel identity changed between runs");
   p.side=side;p.sector=sector;p.layer=layer;p.category=category;
   int rawfee=iv(r,"fee"),chip=iv(r,"sampa");
   int region=layer<=22?1:(layer<=38?2:3);
   int hvbin=layer<=22?(layer-7)/2:(layer<=38?8+layer-23:24+2*(layer-39)+(phiIndex>=96));
   bool isHV=hv.count({side,sector,hvbin});
   bool isFEE=fee.count({ebdc,rawfee});
   bool isSAMPA=!isFEE&&sampa.count({side,sector,region,rawfee,chip});
   bool isWTF=!isHV&&!isFEE&&!isSAMPA&&std::isfinite(epsilon)&&epsilon<0.20;
   if(isWTF){
    p.mask|=(1u<<ir);++perrun[ir][side];
    // 1=D, 2=VD, 3=SCD; exact floating-point zero is intentional.
    p.severity[ir]=(epsilon==0.0f)?3:((epsilon<0.05f)?2:1);
   }
  }
  std::cout<<"Run "<<run<<": SOUTH="<<perrun[ir][0]<<" NORTH="<<perrun[ir][1]<<" WTF pads\n";
 }
 long long hist[2][4]={{0}};long long patterns[2][8]={{0}};
 long long catHist[2][4][4]={{{0}}};long long catPatterns[2][4][8]={{{0}}};
 gSystem->mkdir("onlmon/csv",true);
 const std::string out="onlmon/csv/tpc_wtf_severity_persistence_79512_79514.csv";
 std::ofstream f(out);if(!f)throw std::runtime_error("Cannot write "+out);
 f<<"side,ebdc,root_bin,sector,layer,pad_category,severity_79512,severity_79513,severity_79514,n_wtf_runs\n";
 for(const auto &kv:pads){const auto &p=kv.second;int m=p.mask;int n=((m&1)!=0)+((m&2)!=0)+((m&4)!=0);
  ++hist[p.side][n];++patterns[p.side][m];
  if(p.category<1||p.category>3)throw std::runtime_error("Invalid pad category in channels tree");
  ++catHist[p.side][p.category][n];++catPatterns[p.side][p.category][m];
  if(n)f<<p.side<<','<<kv.first.first<<','<<kv.first.second<<','<<p.sector<<','<<p.layer<<','<<p.category<<','<<p.severity[0]<<','<<p.severity[1]<<','<<p.severity[2]<<','<<n<<'\n';
 }
 std::cout<<"\nWTF persistence across runs 79512, 79513, 79514 (distinct electronic pads)\n";
 std::cout<<"Number of runs     SOUTH       NORTH       TOTAL\n";
 for(int n=3;n>=0;--n)std::cout<<Form("%14d %11lld %11lld %11lld\n",n,hist[0][n],hist[1][n],hist[0][n]+hist[1][n]);
 std::cout<<"\nExact run membership (1=79512, 2=79513, 4=79514):\n";
 for(int m=1;m<8;++m)std::cout<<Form("  %d%d%d  SOUTH=%lld NORTH=%lld\n",!!(m&1),!!(m&2),!!(m&4),patterns[0][m],patterns[1][m]);

 const char *catNames[4]={"invalid","SAFE","NEAR_EDGE","EDGE"};
 std::cout<<"\nWTF persistence by pad category (distinct pads; percentages of category population):\n";
 std::cout<<"SIDE   CATEGORY      ALL_PADS       3 RUNS         2 RUNS         1 RUN        0 RUN\n";
 for(int side=0;side<2;++side)for(int c=1;c<=3;++c){
  long long total=0;for(int n=0;n<=3;++n)total+=catHist[side][c][n];
  std::cout<<Form("%-6s %-11s %9lld",side==0?"SOUTH":"NORTH",catNames[c],total);
  for(int n=3;n>=0;--n)std::cout<<Form(" %7lld (%5.2f%%)",catHist[side][c][n],total?100.*catHist[side][c][n]/total:0.);
  std::cout<<"\n";
 }
 std::cout<<"\nExact run patterns by category (bit order 79512, 79513, 79514):\n";
 for(int side=0;side<2;++side)for(int c=1;c<=3;++c){
  std::cout<<(side==0?"SOUTH ":"NORTH ")<<catNames[c]<<": ";
  for(int m=1;m<8;++m)std::cout<<Form(" %d%d%d=%lld",!!(m&1),!!(m&2),!!(m&4),catPatterns[side][c][m]);
  std::cout<<"\n";
 }
 const std::string summary="onlmon/csv/tpc_wtf_severity_by_pad_category_79512_79514.csv";
 std::ofstream fs(summary);if(!fs)throw std::runtime_error("Cannot write "+summary);
 fs<<"side,category,total_pads,n_runs,n_pads,percent_of_category\n";
 for(int side=0;side<2;++side)for(int c=1;c<=3;++c){
  long long total=0;for(int n=0;n<=3;++n)total+=catHist[side][c][n];
  for(int n=0;n<=3;++n)fs<<side<<','<<catNames[c]<<','<<total<<','<<n<<','<<catHist[side][c][n]<<','<<(total?100.*catHist[side][c][n]/total:0.)<<'\n';
 }
 std::cout<<"Wrote "<<summary<<"\n";
 std::cout<<"Wrote "<<out<<" (only pads WTF in >=1 run)\n";

 // Each severity is counted independently; a pad may change severity between runs.
 const char *sevName[4]={"NONE","WTF_D","WTF_VD","WTF_SCD"};
 long long sevCount[2][4][4]={{{0}}};
 long long sevPattern[2][4][8]={{{0}}};
 long long cross[2][4][4]={{{0}}};
 long long byCat[2][4][4][4]={{{{0}}}};
 for(const auto &kv:pads){
  const auto &p=kv.second;
  for(int sev=1;sev<=3;++sev){
   int mask=0;
   for(int ir=0;ir<3;++ir)if(p.severity[ir]==sev)mask|=(1<<ir);
   int n=int(bool(mask&1))+int(bool(mask&2))+int(bool(mask&4));
   ++sevCount[p.side][sev][n];++sevPattern[p.side][sev][mask];
   ++byCat[p.side][p.category][sev][n];
  }
  // Transition matrix: runs 79512->79513 and 79513->79514.
  for(int ir=0;ir<2;++ir)++cross[p.side][p.severity[ir]][p.severity[ir+1]];
 }
 const std::string sevCsv="onlmon/csv/tpc_wtf_severity_summary_79512_79514.csv";
 std::ofstream sc(sevCsv);if(!sc)throw std::runtime_error("Cannot write "+sevCsv);
 sc<<"side,pad_category,severity,n_runs,n_pads,category_population,percent_of_category\n";
 std::cout<<"\nWTF SEVERITY PERSISTENCE (exact category, not merely epsilon < 0.20)\n";
 std::cout<<"SIDE  SEVERITY      3 RUNS    2 RUNS    1 RUN    0 RUN\n";
 for(int side=0;side<2;++side)for(int sev=1;sev<=3;++sev){
  std::cout<<Form("%-5s %-9s %9lld %9lld %9lld %9lld\n",side==0?"SOUTH":"NORTH",sevName[sev],sevCount[side][sev][3],sevCount[side][sev][2],sevCount[side][sev][1],sevCount[side][sev][0]);
  std::cout<<"  Patterns (79512,79513,79514):";
  for(int mask=1;mask<8;++mask)std::cout<<Form(" %d%d%d=%lld",!!(mask&1),!!(mask&2),!!(mask&4),sevPattern[side][sev][mask]);
  std::cout<<"\n";
 }
 std::cout<<"\nBY PAD GEOMETRY (exact severity, 3/2/1 runs):\n";
 for(int side=0;side<2;++side)for(int c=1;c<=3;++c){
  long long total=0;for(int n=0;n<=3;++n)total+=catHist[side][c][n];
  for(int sev=1;sev<=3;++sev){
   std::cout<<Form("%-5s %-9s %-8s 3=%5lld 2=%5lld 1=%5lld\n",side==0?"SOUTH":"NORTH",catNames[c],sevName[sev],byCat[side][c][sev][3],byCat[side][c][sev][2],byCat[side][c][sev][1]);
   for(int n=0;n<=3;++n)sc<<side<<','<<catNames[c]<<','<<sevName[sev]<<','<<n<<','<<byCat[side][c][sev][n]<<','<<total<<','<<(total?100.*byCat[side][c][sev][n]/total:0.)<<'\n';
  }
 }
 std::cout<<"\nSEVERITY TRANSITIONS (pooled adjacent run pairs; NONE includes non-WTF):\n";
 for(int side=0;side<2;++side){
  std::cout<<(side==0?"SOUTH":"NORTH")<<"\n           TO: NONE       D      VD     SCD\n";
  for(int from=0;from<=3;++from){
   std::cout<<Form("FROM %-7s",sevName[from]);
   for(int to=0;to<=3;++to)std::cout<<Form(" %7lld",cross[side][from][to]);
   std::cout<<"\n";
  }
 }
 std::cout<<"Wrote "<<sevCsv<<"\n";

 }catch(const std::exception &e){Error("count_tpc_wtf_persistence","%s",e.what());}
}
