// Run from deadarea:
// root -l -b -q 'plot_tpc_always.C()'
// Optional: root -l -b -q 'plot_tpc_always.C("onlmon/csv", "tpc_always", "alltpc_runlist_PRUNED.txt")'

#include <TCanvas.h>
#include <TFile.h>
#include <TH1D.h>
#include <TStyle.h>
#include <TSystem.h>
#include <TAxis.h>
#include <TString.h>

#include <algorithm>
#include <cmath>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <limits>
#include <map>
#include <set>
#include <sstream>
#include <string>
#include <vector>
#include <dirent.h>

namespace {
std::vector<std::string> splitCsv(const std::string& line) {
  std::vector<std::string> out;
  std::stringstream ss(line);
  std::string field;
  while (std::getline(ss, field, ',')) out.push_back(field);
  return out;
}

bool parseInt(const std::string& s, int& v) {
  try { size_t p = 0; int x = std::stoi(s, &p); if (p != s.size()) return false; v = x; return true; }
  catch (...) { return false; }
}
bool parseDouble(const std::string& s, double& v) {
  try { size_t p = 0; double x = std::stod(s, &p); if (p != s.size() || !std::isfinite(x)) return false; v = x; return true; }
  catch (...) { return false; }
}

bool readAlways(const std::string& path, int expectedRun, std::vector<double>& values,
                std::string& reason) {
  std::ifstream in(path);
  if (!in) { reason = "cannot open"; return false; }
  std::string line;
  if (!std::getline(in, line)) { reason = "empty file"; return false; }
  const auto headers = splitCsv(line);
  std::map<std::string, size_t> col;
  for (size_t i = 0; i < headers.size(); ++i) col[headers[i]] = i;
  for (const auto& name : {"run", "tpcmon", "always"}) {
    if (!col.count(name)) { reason = std::string("missing column ") + name; return false; }
  }
  std::set<int> seen;
  while (std::getline(in, line)) {
    if (line.empty()) continue;
    auto f = splitCsv(line);
    if (f.size() <= std::max({col["run"], col["tpcmon"], col["always"]})) {
      reason = "short CSV row"; return false;
    }
    int run = -1, server = -1;
    double always = 0;
    if (!parseInt(f[col["run"]], run) || run != expectedRun ||
        !parseInt(f[col["tpcmon"]], server) || server < 0 || server >= 48 ||
        !parseDouble(f[col["always"]], always) || always < 0) {
      reason = "invalid run/server/always value"; return false;
    }
    if (!seen.insert(server).second) { reason = "duplicate tpcmon server"; return false; }
    values.push_back(always);
  }
  if (seen.size() != 48 || values.size() != 48) {
    reason = "expected 48 distinct servers, got " + std::to_string(seen.size());
    return false;
  }
  return true;
}

std::set<int> readRunList(const std::string& path) {
  std::set<int> runs;
  std::ifstream in(path);
  std::string line;
  while (std::getline(in, line)) {
    // Accept a plain one-run-per-line list, optionally with comments.
    auto hash = line.find('#');
    if (hash != std::string::npos) line.erase(hash);
    std::istringstream ss(line);
    int run; std::string extra;
    if (ss >> run && !(ss >> extra) && run > 0) runs.insert(run);
  }
  return runs;
}

std::set<int> discoverRuns(const std::string& dir) {
  std::set<int> runs;
  DIR* d = opendir(dir.c_str());
  if (!d) return runs;
  while (dirent* ent = readdir(d)) {
    const std::string name = ent->d_name;
    const std::string prefix = "tpc_afterburner_", suffix = ".csv";
    if (name.size() <= prefix.size() + suffix.size() ||
        name.compare(0, prefix.size(), prefix) != 0 ||
        name.compare(name.size() - suffix.size(), suffix.size(), suffix) != 0) continue;
    int run;
    if (parseInt(name.substr(prefix.size(), name.size() - prefix.size() - suffix.size()), run) && run > 0)
      runs.insert(run);
  }
  closedir(d);
  return runs;
}
}

void plot_tpc_always(const char* csvDir = "onlmon/csv",
                     const char* outputPrefix = "tpc_always",
                     const char* runList = "") {
  const std::string dir(csvDir), prefix(outputPrefix);
  std::set<int> runs = (runList && *runList) ? readRunList(runList) : discoverRuns(dir);
  if (runs.empty()) {
    std::cerr << "ERROR: No runs found. Check CSV directory or run list.\n";
    return;
  }

  struct Stats { double minimum, mean, rms, relativeRms; };
  std::map<int, Stats> good;
  std::map<int, std::string> rejected;
  for (int run : runs) {
    std::vector<double> a;
    std::string reason;
    const std::string path = dir + "/tpc_afterburner_" + std::to_string(run) + ".csv";
    if (!readAlways(path, run, a, reason)) { rejected[run] = reason; continue; }
    double sum = 0, minval = *std::min_element(a.begin(), a.end());
    for (double v : a) sum += v;
    const double mean = sum / a.size();
    double var = 0;
    for (double v : a) var += (v - mean) * (v - mean);
    const double rms = std::sqrt(var / a.size());
    good[run] = {minval, mean, rms, mean > 0 ? rms / mean : 0.0};
  }
  if (good.empty()) {
    std::cerr << "ERROR: No valid 48-server CSVs found.\n";
    for (const auto& p : rejected) std::cerr << p.first << ": " << p.second << "\n";
    return;
  }

  const int first = good.begin()->first, last = good.rbegin()->first;
  const int nBins = last - first + 1;
  TH1D hMin("hAlwaysMin", "Minimum TPCMON Always count;Run number;Minimum Always count", nBins, first - 0.5, last + 0.5);
  TH1D hMean("hAlwaysMean", "Mean TPCMON Always count;Run number;Mean Always count", nBins, first - 0.5, last + 0.5);
  TH1D hRms("hAlwaysRMS", "TPCMON Always standard deviation;Run number;RMS spread of Always counts", nBins, first - 0.5, last + 0.5);
  TH1D hRel("hAlwaysRelRMS", "TPCMON Always relative RMS;Run number;RMS / Mean", nBins, first - 0.5, last + 0.5);
  for (auto& p : good) {
    const int bin = p.first - first + 1;
    hMin.SetBinContent(bin, p.second.minimum);
    hMean.SetBinContent(bin, p.second.mean);
    hRms.SetBinContent(bin, p.second.rms);
    hRel.SetBinContent(bin, p.second.relativeRms);
  }

  std::ofstream summary(prefix + "_summary.csv");
  summary << "run,AlwaysMin,AlwaysMean,AlwaysRMS,AlwaysRelRMS\n";
  summary << std::setprecision(12);
  for (const auto& p : good)
    summary << p.first << ',' << p.second.minimum << ',' << p.second.mean << ','
            << p.second.rms << ',' << p.second.relativeRms << '\n';
  summary.close();

  std::ofstream failures(prefix + "_rejected.csv");
  failures << "run,reason\n";
  for (const auto& p : rejected) failures << p.first << ",\"" << p.second << "\"\n";
  failures.close();

  TFile out((prefix + ".root").c_str(), "RECREATE");
  hMin.Write(); hMean.Write(); hRms.Write(); hRel.Write();
  out.Close();

  gStyle->SetOptStat(0);
  TCanvas canvas("cAlways", "TPCMON Always by run", 1600, 1000);
  canvas.Divide(2, 2);
  TH1D* plots[] = {&hMin, &hMean, &hRms, &hRel};
  for (int i = 0; i < 4; ++i) {
    canvas.cd(i + 1);
    gPad->SetGridx(); gPad->SetGridy();
    gPad->SetLeftMargin(0.12);
    plots[i]->SetLineWidth(1);
    plots[i]->Draw("HIST");
  }
  canvas.SaveAs((prefix + ".pdf").c_str());
  std::cout << "Runs considered: " << runs.size() << ", valid: " << good.size()
            << ", rejected: " << rejected.size() << '\n'
            << "Created: " << prefix << ".root, " << prefix << ".pdf, "
            << prefix << "_summary.csv, " << prefix << "_rejected.csv\n";
}
