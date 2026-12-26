#include <TFile.h>
#include <TTree.h>
#include <TCanvas.h>
#include <TGraph.h>
#include <TAxis.h>
#include <TLatex.h>
#include <TLine.h>
#include <TPad.h>

#include <algorithm>
#include <map>
#include <string>
#include <vector>
#include <iostream>


void plot_worst_gems()
{
  const double DELTA_CUT = 0.25;

  // ------------------------------------------------------------
  // First find the ten GEMs with the most |delta N_app| > 0.25.
  // ------------------------------------------------------------

  TFile *fdelta = TFile::Open("tpc_gem_delta.root");
  TTree *delta = (TTree *) fdelta->Get("delta");

  std::string *ch_name = nullptr;
  double delta_N_app;
  int ground_path_exception;

  delta->SetBranchAddress("ch_name", &ch_name);
  delta->SetBranchAddress("delta_N_app", &delta_N_app);
  delta->SetBranchAddress("ground_path_exception",
                          &ground_path_exception);

  std::map<std::string, int> counts;

  for (Long64_t i = 0; i < delta->GetEntries(); ++i)
  {
    delta->GetEntry(i);

    if (ground_path_exception) continue;

    if (std::abs(delta_N_app) > DELTA_CUT)
      ++counts[*ch_name];
  }

  std::vector<std::pair<std::string, int>> ranking;

  for (const auto &item : counts)
    ranking.push_back(item);

  std::sort(
    ranking.begin(),
    ranking.end(),
    [](const auto &a, const auto &b)
    {
      return a.second > b.second;
    });

  if (ranking.size() > 10)
    ranking.resize(10);

  std::cout << std::endl;
  std::cout << "Ten GEMs with most |delta N_app| > "
            << DELTA_CUT << std::endl;
  std::cout << "------------------------------------"
            << std::endl;

  for (size_t i = 0; i < ranking.size(); ++i)
  {
    std::cout
      << i + 1 << "  "
      << ranking[i].first << "  "
      << ranking[i].second
      << " changes"
      << std::endl;
  }

  // ------------------------------------------------------------
  // Now get their complete N_app histories.
  // ------------------------------------------------------------

  TFile *fgem = TFile::Open("tpc_gem_napp.root");
  TTree *gem = (TTree *) fgem->Get("gem");

  std::string *gem_name = nullptr;
  Long64_t reference_time;
  double N_app;

  gem->SetBranchAddress("ch_name", &gem_name);
  gem->SetBranchAddress("reference_time", &reference_time);
  gem->SetBranchAddress("N_app", &N_app);

  std::map<std::string, std::vector<double>> times;
  std::map<std::string, std::vector<double>> napps;

  for (Long64_t i = 0; i < gem->GetEntries(); ++i)
  {
    gem->GetEntry(i);

    bool wanted = false;

    for (const auto &r : ranking)
    {
      if (*gem_name == r.first)
      {
        wanted = true;
        break;
      }
    }

    if (!wanted) continue;

    times[*gem_name].push_back((double)reference_time);
    napps[*gem_name].push_back(N_app);
  }

  // ------------------------------------------------------------
  // Draw.
  // ------------------------------------------------------------

  TCanvas *c =
    new TCanvas("c_worst",
                "Ten most variable GEMs",
                1600, 1000);

  c->Divide(2, 5);

  std::vector<TGraph *> graphs;

  for (size_t i = 0; i < ranking.size(); ++i)
  {
    c->cd(i + 1);

    const std::string &name = ranking[i].first;

    TGraph *g = new TGraph(
      times[name].size(),
      times[name].data(),
      napps[name].data());

    graphs.push_back(g);

    std::string title =
      name +
      "   (" +
      std::to_string(ranking[i].second) +
      " changes);Date;N_{app}";

    g->SetTitle(title.c_str());

    g->SetMarkerStyle(20);
    g->SetMarkerSize(0.45);

    g->Draw("AP");

    g->GetXaxis()->SetTimeDisplay(1);
    g->GetXaxis()->SetTimeFormat("%m/%d");
    g->GetXaxis()->SetTimeOffset(0, "gmt");

    g->GetYaxis()->SetTitle("N_{app}");

    // ----------------------------------------------------------
    // Draw beam-period boundaries.
    //
    // AuAu : through 2025-12-08 08:41
    // pp   : 2025-12-10 02:06 through 2026-01-20 08:00
    // OO   : begins 2026-02-01 00:49
    // ----------------------------------------------------------

    const double aua_end  = 1765201266;
    const double pp_begin = 1765350388;
    const double pp_end   = 1768914019;
    const double oo_begin = 1769924963;

    gPad->Update();

    double ymin = gPad->GetUymin();
    double ymax = gPad->GetUymax();

    double boundaries[] =
    {
      aua_end,
      pp_begin,
      pp_end,
      oo_begin
    };

    for (double x : boundaries)
    {
      TLine *line =
        new TLine(x, ymin, x, ymax);

      line->SetLineStyle(2);
      line->SetLineWidth(2);
      line->SetLineColor(kRed);
      line->Draw();
    }
  }

  c->Update();
}
