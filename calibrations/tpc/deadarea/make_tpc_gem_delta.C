#include <TFile.h>
#include <TTree.h>

#include <algorithm>
#include <iostream>
#include <map>
#include <string>
#include <vector>


struct Observation
{
  Long64_t time;
  double napp;
  int interval_index;
};


void make_tpc_gem_delta()
{
  TFile *fin = TFile::Open("tpc_gem_napp.root");

  if (!fin || fin->IsZombie())
  {
    std::cerr << "Could not open tpc_gem_napp.root" << std::endl;
    return;
  }

  TTree *gem = (TTree *) fin->Get("gem");

  if (!gem)
  {
    std::cerr << "Could not find tree gem" << std::endl;
    return;
  }

  std::string *ch_name = nullptr;
  Long64_t reference_time;
  double N_app;
  int interval_index;
  int ground_path_exception;

  gem->SetBranchAddress("ch_name", &ch_name);
  gem->SetBranchAddress("reference_time", &reference_time);
  gem->SetBranchAddress("N_app", &N_app);
  gem->SetBranchAddress("interval_index", &interval_index);
  gem->SetBranchAddress("ground_path_exception",
                        &ground_path_exception);

  // Gather the observations independently for each GEM.
  std::map<std::string, std::vector<Observation>> history;
  std::map<std::string, int> ground_path;

  Long64_t nentries = gem->GetEntries();

  for (Long64_t i = 0; i < nentries; ++i)
  {
    gem->GetEntry(i);

    history[*ch_name].push_back(
      {reference_time, N_app, interval_index});

    ground_path[*ch_name] = ground_path_exception;
  }

  TFile *fout =
    TFile::Open("tpc_gem_delta.root", "RECREATE");

  TTree *delta =
    new TTree("delta",
              "Change in GEM N_app between standby epochs");

  std::string channel;

  Long64_t previous_time;
  Long64_t reference_time_out;

  int previous_interval;
  int interval_index_out;

  double previous_N_app;
  double N_app_out;
  double delta_N_app;

  int ground_path_exception_out;

  delta->Branch("ch_name", &channel);

  delta->Branch("previous_time", &previous_time);
  delta->Branch("reference_time", &reference_time_out);

  delta->Branch("previous_interval", &previous_interval);
  delta->Branch("interval_index", &interval_index_out);

  delta->Branch("previous_N_app", &previous_N_app);
  delta->Branch("N_app", &N_app_out);
  delta->Branch("delta_N_app", &delta_N_app);

  delta->Branch("ground_path_exception",
                &ground_path_exception_out);

  Long64_t ndelta = 0;

  for (auto &item : history)
  {
    channel = item.first;
    auto &v = item.second;

    std::sort(
      v.begin(), v.end(),
      [](const Observation &a, const Observation &b)
      {
        return a.time < b.time;
      });

    if (v.size() != 721)
    {
      std::cerr
        << "WARNING: "
        << channel
        << " has "
        << v.size()
        << " observations"
        << std::endl;
    }

    ground_path_exception_out = ground_path[channel];

    for (size_t i = 1; i < v.size(); ++i)
    {
      previous_time      = v[i-1].time;
      reference_time_out = v[i].time;

      previous_interval  = v[i-1].interval_index;
      interval_index_out = v[i].interval_index;

      previous_N_app = v[i-1].napp;
      N_app_out      = v[i].napp;

      delta_N_app =
        N_app_out - previous_N_app;

      delta->Fill();
      ++ndelta;
    }
  }

  fout->cd();
  delta->Write();
  fout->Close();
  fin->Close();

  std::cout << std::endl;
  std::cout << "TPC GEM DELTA BUILD COMPLETE" << std::endl;
  std::cout << "----------------------------" << std::endl;
  std::cout << "GEMs         : " << history.size() << std::endl;
  std::cout << "delta entries: " << ndelta << std::endl;
  std::cout << "expected     : " << 288 * 720 << std::endl;
}
