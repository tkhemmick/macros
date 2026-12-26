// From the deadarea directory:
// root -l -b -q 'add_tpc_duration.C()'
// Optional arguments: input ROOT, durations CSV, output ROOT.

#include <TFile.h>
#include <TTree.h>
#include <TBranch.h>
#include <TObject.h>
#include <algorithm>
#include <cctype>
#include <fstream>
#include <iostream>
#include <map>
#include <sstream>
#include <string>
#include <vector>

namespace {
std::string trim(std::string s) {
  auto notSpace = [](unsigned char c) { return !std::isspace(c); };
  s.erase(s.begin(), std::find_if(s.begin(), s.end(), notSpace));
  s.erase(std::find_if(s.rbegin(), s.rend(), notSpace).base(), s.end());
  return s;
}
std::vector<std::string> fields(const std::string& line) {
  std::vector<std::string> v;
  std::istringstream ss(line);
  std::string s;
  while (std::getline(ss, s, ',')) v.push_back(trim(s));
  return v;
}
}

void add_tpc_duration(const char* inputRoot = "tpc_always_tree.root",
                      const char* durationCsv = "run_durations.csv",
                      const char* outputRoot = "tpc_always_with_duration.root") {
  std::ifstream csv(durationCsv);
  if (!csv) { std::cerr << "ERROR: Cannot open " << durationCsv << '\n'; return; }

  std::string line;
  if (!std::getline(csv, line)) { std::cerr << "ERROR: Empty duration CSV\n"; return; }
  auto header = fields(line);
  int runCol = -1, durationCol = -1;
  for (size_t i = 0; i < header.size(); ++i) {
    if (header[i] == "run") runCol = static_cast<int>(i);
    if (header[i] == "duration_seconds") durationCol = static_cast<int>(i);
  }
  if (runCol < 0 || durationCol < 0) {
    std::cerr << "ERROR: CSV needs run and duration_seconds columns\n";
    return;
  }

  std::map<int, double> durations;
  int malformed = 0, duplicate = 0;
  while (std::getline(csv, line)) {
    if (trim(line).empty()) continue;
    auto v = fields(line);
    if (v.size() <= static_cast<size_t>(std::max(runCol, durationCol))) {
      ++malformed; continue;
    }
    try {
      size_t p = 0, q = 0;
      int run = std::stoi(v[runCol], &p);
      if (p != v[runCol].size()) throw std::invalid_argument("run");
      double seconds = std::stod(v[durationCol], &q);
      if (q != v[durationCol].size() || seconds < 0) throw std::invalid_argument("duration");
      if (!durations.emplace(run, seconds).second) ++duplicate;
    } catch (...) { ++malformed; }
  }
  if (duplicate) {
    std::cerr << "ERROR: " << duplicate << " duplicate run numbers in duration CSV\n";
    return;
  }
  std::cout << "Loaded durations for " << durations.size() << " runs";
  if (malformed) std::cout << " (skipped " << malformed << " malformed rows)";
  std::cout << '\n';

  TFile in(inputRoot, "READ");
  if (in.IsZombie()) { std::cerr << "ERROR: Cannot open " << inputRoot << '\n'; return; }
  TTree* oldTree = nullptr;
  in.GetObject("tAlways", oldTree);
  if (!oldTree || !oldTree->GetBranch("run")) {
    std::cerr << "ERROR: Missing tAlways tree or run branch\n"; return;
  }
  if (oldTree->GetBranch("duration_seconds") || oldTree->GetBranch("duration_minutes")) {
    std::cerr << "ERROR: Duration branches already exist in input; refusing duplicate branches\n";
    return;
  }
  if (std::string(inputRoot) == outputRoot) {
    std::cerr << "ERROR: Input and output ROOT filenames must differ\n"; return;
  }

  Int_t run = 0;
  oldTree->SetBranchAddress("run", &run);
  TFile out(outputRoot, "RECREATE");
  if (out.IsZombie()) { std::cerr << "ERROR: Cannot create " << outputRoot << '\n'; return; }
  out.cd();
  TTree* newTree = oldTree->CloneTree(0);  // preserve existing branches and values
  Double_t duration_seconds = -1.0;
  Double_t duration_minutes = -1.0;
  newTree->Branch("duration_seconds", &duration_seconds, "duration_seconds/D");
  newTree->Branch("duration_minutes", &duration_minutes, "duration_minutes/D");

  Long64_t matched = 0, missing = 0;
  double totalSeconds = 0;
  for (Long64_t i = 0; i < oldTree->GetEntries(); ++i) {
    oldTree->GetEntry(i);
    auto it = durations.find(run);
    if (it == durations.end()) {
      duration_seconds = duration_minutes = -1.0;
      ++missing;
      std::cerr << "WARNING: No duration for run " << run << '\n';
    } else {
      duration_seconds = it->second;
      duration_minutes = duration_seconds / 60.0;
      totalSeconds += duration_seconds;
      ++matched;
    }
    newTree->Fill();
  }
  const Long64_t entriesWritten = newTree->GetEntries();
  out.cd();
  newTree->Write();
  out.Close();
  in.Close();
  std::cout << "Wrote " << outputRoot << " with " << entriesWritten
            << " entries; matched " << matched << ", missing " << missing << '\n'
            << "Total matched DAQ duration: " << totalSeconds / 3600.0 << " hours\n";
  if (missing) std::cout << "Missing durations are -1; exclude them in time sums.\n";
}
