// Standalone diagnostic. No changes to afterburner or physics selections.
// Run: root -l -b -q 'validate_tpc_halfsector_wiring.C(79513)'
// Optional: root -l -b -q 'validate_tpc_halfsector_wiring.C(79513,"TPCMON")'
#include <TFile.h>
#include <TH1.h>
#include <TH1D.h>
#include <TCanvas.h>
#include <TGraph.h>
#include <TPad.h>
#include <TLegend.h>
#include <TSystem.h>
#include <TError.h>
#include <TString.h>
#include <array>
#include <fstream>
#include <iostream>
#include <memory>
#include <cmath>

void validate_tpc_halfsector_wiring(int run, const char* directory="TPCMON") {
  constexpr int nservers=24, nbins=6656;
  std::array<double,nbins> sum0{},sum1{};
  for(int server=0;server<48;++server){
    const TString path=Form("%s/Run_%d-TPCMON_%d.root",directory,run,server);
    std::unique_ptr<TFile> file(TFile::Open(path,"READ"));
    if(!file || file->IsZombie()){
      Error("validate_tpc_halfsector_wiring","Cannot open %s",path.Data());return;
    }
    auto* hist=dynamic_cast<TH1*>(file->Get("Channels_in_Packet"));
    if(!hist || hist->GetNbinsX()!=nbins){
      Error("validate_tpc_halfsector_wiring","Missing or wrong-sized Channels_in_Packet in %s",path.Data());return;
    }
    auto& sum=(server<nservers)?sum0:sum1;
    for(int b=1;b<=nbins;++b){
      const double v=hist->GetBinContent(b);
      if(!std::isfinite(v)||v<0){
        Error("validate_tpc_halfsector_wiring","Invalid occupancy server=%d bin=%d value=%g",server,b,v);return;
      }
      sum[b-1]+=v;
    }
  }
  gSystem->mkdir("onlmon/csv",true);
  const TString csvPath=Form("onlmon/csv/tpc_halfsector_wiring_%d.csv",run);
  std::ofstream out(csvPath.Data());
  if(!out){Error("validate_tpc_halfsector_wiring","Cannot write %s",csvPath.Data());return;}
  out<<"run,root_bin,sum0,sum1,assignment\n";
  int count[4]={0,0,0,0}; // 0=neither,1=half0,2=half1,3=overlap
  for(int b=1;b<=nbins;++b){
    const double a=sum0[b-1],c=sum1[b-1];
    const int state=(a>0?1:0)|(c>0?2:0);
    ++count[state];
    const char* name[]={"NEITHER","HALF0","HALF1","OVERLAP"};
    out<<run<<','<<b<<','<<a<<','<<c<<','<<name[state]<<'\n';
  }
  out.close();
  // Log-scale occupancy plots. Zero bins are marked explicitly at the
  // bottom of each panel because logarithmic axes cannot display zero.
  gSystem->mkdir("onlmon/pdf",true);
  const TString pdfPath=Form("onlmon/pdf/tpc_halfsector_wiring_%d.pdf",run);
  TCanvas canvas("wiring_canvas","TPC half-sector wiring",1400,850);
  canvas.Divide(1,2);
  for(int half=0;half<2;++half){
    canvas.cd(half+1);
    gPad->SetLogy();
    gPad->SetGridx();
    auto* h=new TH1D(Form("wiring_sum_%d_%d",run,half),
      Form("Run %d: SUM%d;ROOT channel bin;Summed Channels_in_Packet",run,half),
      nbins,0.5,nbins+0.5);
    h->SetDirectory(nullptr);
    const auto& values=half==0?sum0:sum1;
    double maxval=1.;
    int nzero=0;
    for(int b=1;b<=nbins;++b){
      h->SetBinContent(b,values[b-1]);
      if(values[b-1]>maxval)maxval=values[b-1];
      if(values[b-1]==0)++nzero;
    }
    h->SetMinimum(0.5);
    h->SetMaximum(maxval*3.);
    h->SetLineColor(kBlue+1);
    h->Draw("HIST");
    auto* zeros=new TGraph(nzero);
    zeros->SetName(Form("zero_bins_%d_%d",run,half));
    zeros->SetMarkerStyle(7);
    zeros->SetMarkerColor(kRed+1);
    int j=0;
    for(int b=1;b<=nbins;++b)
      if(values[b-1]==0)zeros->SetPoint(j++,b,0.65);
    zeros->Draw("P SAME");
    auto* legend=new TLegend(0.66,0.78,0.92,0.91);
    legend->AddEntry(h,"Positive occupancy","l");
    legend->AddEntry(zeros,Form("Zero bins (%d), at plot floor",nzero),"p");
    legend->Draw();
  }
  canvas.SaveAs(pdfPath);

  std::cout<<"RUN "<<run<<"  bins="<<nbins
           <<"  HALF0="<<count[1]<<"  HALF1="<<count[2]
           <<"  OVERLAP="<<count[3]<<"  NEITHER="<<count[0]<<'\n'
           <<"Per-bin CSV: "<<csvPath<<'\n'
           <<"Log-scale PDF: "<<pdfPath<<'\n';
  if(count[3]||count[0])
    Warning("validate_tpc_halfsector_wiring","Overlap or unresolved bins found; do not freeze a wiring mask yet");
}
