// Run from deadarea:
// root -l -b -q 'check_tpcmon_statistics.C()'
#include <TFile.h>
#include <TH1.h>
#include <TH2D.h>
#include <TCanvas.h>
#include <TStyle.h>
#include <TSystem.h>
#include <TString.h>
#include <algorithm>
#include <cmath>
#include <fstream>
#include <iostream>
#include <limits>
#include <memory>
#include <sstream>
#include <string>
#include <vector>

void check_tpcmon_statistics(const char* runlist="alltpc_runlist_PRUNED.txt",
                            const char* directory="TPCMON",
                            const char* outputDirectory="onlmon/monitor_stats") {
  std::ifstream input(runlist);
  if (!input) { std::cerr << "Cannot open run list: " << runlist << '\n'; return; }
  std::vector<int> runs;
  std::string line;
  while (std::getline(input,line)) {
    if (line.empty() || line[0]=='#') continue;
    std::istringstream ss(line);
    int run=0;
    if (ss >> run && run>0) runs.push_back(run);
  }
  if (runs.empty()) { std::cerr << "No runs found\n"; return; }
  std::sort(runs.begin(),runs.end());
  runs.erase(std::unique(runs.begin(),runs.end()),runs.end());
  gSystem->mkdir(outputDirectory,true);
  TString csvPath=Form("%s/tpcmon_statistics.csv",outputDirectory);
  std::ofstream csv(csvPath.Data());
  if (!csv) { std::cerr << "Cannot write " << csvPath << '\n'; return; }
  csv << "run,tpcmon,ebdc,half,always,packet_entries,packet_integral,status\n";

  struct Record { int run; double always,entries; };
  std::vector<Record> good;
  double maxAlways=0,maxEntries=0;
  long long ok=0,bad=0;
  for (int run : runs) {
    for (int server=0;server<48;++server) {
      const int ebdc=server%24, half=server/24;
      TString path=Form("%s/Run_%d-TPCMON_%d.root",directory,run,server);
      std::unique_ptr<TFile> f(TFile::Open(path,"READ"));
      if (!f || f->IsZombie()) {
        csv << run << ',' << server << ',' << ebdc << ',' << half << ",,,,MISSING_OR_UNREADABLE\n";
        ++bad; continue;
      }
      auto* a=dynamic_cast<TH1*>(f->Get("Channels_Always"));
      auto* p=dynamic_cast<TH1*>(f->Get("Channels_in_Packet"));
      if (!a || !p || p->GetNbinsX()!=6656 || a->GetNbinsX()<1) {
        csv << run << ',' << server << ',' << ebdc << ',' << half << ",,,,BAD_HISTOGRAM\n";
        ++bad; continue;
      }
      const double always=a->GetBinContent(1);
      const double entries=p->GetEntries();
      const double integral=p->Integral(1,p->GetNbinsX());
      const bool valid=std::isfinite(always) && std::isfinite(entries) &&
                       std::isfinite(integral);
      const char* status=!valid ? "NONFINITE" : (always<=0 ? "ZERO_ALWAYS" : "OK");
      csv << run << ',' << server << ',' << ebdc << ',' << half << ','
          << always << ',' << entries << ',' << integral << ',' << status << '\n';
      if (!valid) { ++bad; continue; }
      ++ok;
      good.push_back({run,always,entries});
      maxAlways=std::max(maxAlways,always);
      maxEntries=std::max(maxEntries,entries);
    }
  }
  csv.close();
  // Integer run numbers lie at bin centers. Each valid server contributes one Fill.
  const int first=runs.front(),last=runs.back();
  const int nx=last-first+1;
  const int ny=200;
  TH2D hAlways("hAlways","TPCMON Channels_Always;Run number;Channels_Always bin 1",
               nx,first-0.5,last+0.5,ny,0,std::max(1.,maxAlways*1.01));
  TH2D hEntries("hEntries","TPCMON Channels_in_Packet;Run number;GetEntries()",
                nx,first-0.5,last+0.5,ny,0,std::max(1.,maxEntries*1.01));
  for (const auto& r : good) {
    hAlways.Fill(r.run,r.always);
    hEntries.Fill(r.run,r.entries);
  }
  gStyle->SetOptStat(0);
  TCanvas canvas("c_monitor_stats","TPCMON monitoring statistics",1500,850);
  canvas.SetRightMargin(0.14);
  canvas.SetLeftMargin(0.10);
  hAlways.Draw("COLZ");
  canvas.SaveAs(Form("%s/tpcmon_always_vs_run.pdf",outputDirectory));
  hEntries.Draw("COLZ");
  canvas.SaveAs(Form("%s/tpcmon_entries_vs_run.pdf",outputDirectory));
  std::cout << "Runs: " << runs.size() << ", valid server records: " << ok
            << ", invalid/missing: " << bad << "\nCSV: " << csvPath << '\n';
}
