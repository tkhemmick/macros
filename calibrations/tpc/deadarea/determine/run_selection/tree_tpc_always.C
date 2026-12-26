// Run from deadarea:
// root -l -b -q 'plot_tpc_always.C()'
// Optional: root -l -b -q 'plot_tpc_always.C("onlmon/csv", "tpc_always", "alltpc_runlist_PRUNED.txt")'

#include <TTree.h>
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

void tree_tpc_always(const char* csvDir = "onlmon/csv",
                     const char* outputPrefix = "tpc_always",
                     const char* runList = "") {
  const std::string dir(csvDir), prefix(outputPrefix);
  std::set<int> runs = (runList && *runList) ? readRunList(runList) : discoverRuns(dir);
  if (runs.empty()) { std::cerr << "ERROR: No runs found.\n"; return; }

  TFile out((prefix + "_tree.root").c_str(), "RECREATE");
  if (out.IsZombie()) { std::cerr << "ERROR: Cannot create ROOT output.\n"; return; }
  TTree tree("tAlways", "TPCMON Always statistics (48 servers per run)");
  Int_t run = 0;
  Double_t AlwaysMin = 0, AlwaysMean = 0, AlwaysRMS = 0, AlwaysRelRMS = 0;
  tree.Branch("run", &run, "run/I");
  tree.Branch("AlwaysMin", &AlwaysMin, "AlwaysMin/D");
  tree.Branch("AlwaysMean", &AlwaysMean, "AlwaysMean/D");
  tree.Branch("AlwaysRMS", &AlwaysRMS, "AlwaysRMS/D");
  tree.Branch("AlwaysRelRMS", &AlwaysRelRMS, "AlwaysRelRMS/D");

  std::ofstream summary(prefix + "_summary.csv");
  summary << "run,AlwaysMin,AlwaysMean,AlwaysRMS,AlwaysRelRMS\n" << std::setprecision(12);
  std::ofstream failures(prefix + "_rejected.csv");
  failures << "run,reason\n";
  int valid = 0, rejected = 0;
  for (int r : runs) {
    std::vector<double> a;
    std::string reason;
    const std::string path = dir + "/tpc_afterburner_" + std::to_string(r) + ".csv";
    if (!readAlways(path, r, a, reason)) {
      failures << r << ",\"" << reason << "\"\n";
      ++rejected;
      continue;
    }
    run = r;
    AlwaysMin = *std::min_element(a.begin(), a.end());
    double sum = 0;
    for (double v : a) sum += v;
    AlwaysMean = sum / a.size();
    double variance = 0;
    for (double v : a) variance += (v - AlwaysMean) * (v - AlwaysMean);
    AlwaysRMS = std::sqrt(variance / a.size());
    AlwaysRelRMS = AlwaysMean > 0 ? AlwaysRMS / AlwaysMean : 0.0;
    tree.Fill();
    summary << run << ',' << AlwaysMin << ',' << AlwaysMean << ','
            << AlwaysRMS << ',' << AlwaysRelRMS << '\n';
    ++valid;
  }
  out.cd();
  tree.Write();
  out.Close();
  std::cout << "Runs considered: " << runs.size() << ", valid: " << valid
            << ", rejected: " << rejected << '\n'
            << "Created: " << prefix << "_tree.root, " << prefix
            << "_summary.csv, " << prefix << "_rejected.csv\n";
}
