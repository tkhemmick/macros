#include <TFile.h>
#include <TTree.h>
#include <TCanvas.h>
#include <TGraph.h>
#include <TAxis.h>
#include <TLine.h>
#include <TPad.h>
#include <cmath>

#include <algorithm>
#include <fstream>
#include <iostream>
#include <map>
#include <sstream>
#include <string>
#include <vector>


struct Plateau
{
  std::string beam_period;
  int plateau_index;

  double begin_time;
  double end_time;

  int n_points;

  double N_app_plateau;
  double N_app_min;
  double N_app_max;

  int is_highest;
};

struct PurpleInterval
{
  std::string beam_period;
  int purple_index;

  double begin_time;
  double end_time;

  int N_purple;

  std::string source;
};

// ------------------------------------------------------------
// Split one CSV line.
//
// Our current plateau CSV contains no quoted fields or commas
// embedded inside fields, so a simple splitter is sufficient.
// ------------------------------------------------------------

std::vector<std::string> split_csv(const std::string &line)
{
  std::vector<std::string> fields;
  std::stringstream ss(line);
  std::string field;

  while (std::getline(ss, field, ','))
    fields.push_back(field);

  return fields;
}


// ------------------------------------------------------------
// Read plateau CSV.
// ------------------------------------------------------------

std::map<std::string, std::vector<Plateau>>
read_plateaus(const std::string &filename)
{
  std::ifstream input(filename);

  if (!input)
  {
    std::cerr
      << "Could not open "
      << filename
      << std::endl;

    exit(1);
  }

  std::string line;

  // Header
  if (!std::getline(input, line))
  {
    std::cerr
      << "Empty plateau file "
      << filename
      << std::endl;

    exit(1);
  }

  std::map<std::string, std::vector<Plateau>> result;

  while (std::getline(input, line))
  {
    if (line.empty()) continue;

    auto f = split_csv(line);

    // Expected columns:
    //
    //  0 beam_period
    //  1 ch_name
    //  2 plateau_index
    //  3 begin_time
    //  4 end_time
    //  5 begin_interval
    //  6 end_interval
    //  7 n_points
    //  8 N_app_plateau
    //  9 N_app_min
    // 10 N_app_max
    // 11 is_highest

    if (f.size() != 12)
    {
      std::cerr
        << "Unexpected CSV field count: "
        << f.size()
        << std::endl;

      exit(1);
    }

    Plateau p;

    p.beam_period   = f[0];
    std::string ch  = f[1];

    p.plateau_index = std::stoi(f[2]);

    p.begin_time    = std::stod(f[3]);
    p.end_time      = std::stod(f[4]);

    p.n_points      = std::stoi(f[7]);

    p.N_app_plateau = std::stod(f[8]);
    p.N_app_min     = std::stod(f[9]);
    p.N_app_max     = std::stod(f[10]);

    p.is_highest    = std::stoi(f[11]);

    result[ch].push_back(p);
  }

  return result;
}

// ------------------------------------------------------------
// Read conservative purple interval CSV.
// ------------------------------------------------------------

std::map<std::string, std::vector<PurpleInterval>>
read_purple_intervals(const std::string &filename)
{
  std::ifstream input(filename);

  if (!input)
  {
    std::cerr
      << "Could not open "
      << filename
      << std::endl;

    exit(1);
  }

  std::string line;

  // Header
  if (!std::getline(input, line))
  {
    std::cerr
      << "Empty purple interval file "
      << filename
      << std::endl;

    exit(1);
  }

  std::map<std::string, std::vector<PurpleInterval>> result;

  while (std::getline(input, line))
  {
    if (line.empty()) continue;

    auto f = split_csv(line);

    // Expected columns:
    //
    // 0 beam_period
    // 1 ch_name
    // 2 purple_index
    // 3 begin_time
    // 4 end_time
    // 5 N_purple
    // 6 source

    if (f.size() != 7)
    {
      std::cerr
        << "Unexpected purple CSV field count: "
        << f.size()
        << std::endl;

      exit(1);
    }

    PurpleInterval p;

    p.beam_period   = f[0];
    std::string ch  = f[1];

    p.purple_index  = std::stoi(f[2]);

    p.begin_time    = std::stod(f[3]);
    p.end_time      = std::stod(f[4]);

    p.N_purple      = std::stoi(f[5]);

    p.source        = f[6];

    result[ch].push_back(p);
  }

  return result;
}

// ------------------------------------------------------------

void plot_gem_plateaus()
{
  // Beam-period boundaries obtained from the DAQ database.

  const double AUAU_END =
    1765201266;

  const double PP_BEGIN =
    1765350388;

  const double PP_END =
    1768914019;

  const double OO_BEGIN =
    1769924963;


  // ----------------------------------------------------------
  // Read plateau determinations.
  // ----------------------------------------------------------

  auto plateaus =
    read_plateaus("tpc_gem_plateaus.csv");

  auto purple_intervals =
    read_purple_intervals("tpc_gem_purple_intervals.csv");

  // ----------------------------------------------------------
  // Read complete GEM histories.
  // ----------------------------------------------------------

  TFile *fgem =
    TFile::Open("tpc_gem_napp.root");

  if (!fgem || fgem->IsZombie())
  {
    std::cerr
      << "Could not open tpc_gem_napp.root"
      << std::endl;

    return;
  }

  TTree *gem =
    (TTree *) fgem->Get("gem");

  if (!gem)
  {
    std::cerr
      << "Could not find tree gem"
      << std::endl;

    return;
  }

  std::string *ch_name = nullptr;

  Long64_t reference_time;
  double N_app;
  int ground_path_exception;

  gem->SetBranchAddress(
    "ch_name",
    &ch_name);

  gem->SetBranchAddress(
    "reference_time",
    &reference_time);

  gem->SetBranchAddress(
    "N_app",
    &N_app);

  gem->SetBranchAddress(
    "ground_path_exception",
    &ground_path_exception);


  std::map<std::string, std::vector<double>> times;
  std::map<std::string, std::vector<double>> napps;

  for (Long64_t i = 0;
       i < gem->GetEntries();
       ++i)
  {
    gem->GetEntry(i);

    // S.12.R1 is deliberately excluded from local N_app
    // interpretation because of its known ground path.

    if (ground_path_exception)
      continue;

    times[*ch_name].push_back(
      (double) reference_time);

    napps[*ch_name].push_back(
      N_app);
  }


  // ----------------------------------------------------------
  // Make deterministic GEM list.
  // ----------------------------------------------------------

  std::vector<std::string> gem_names;

  for (const auto &item : times)
    gem_names.push_back(item.first);

  std::sort(
    gem_names.begin(),
    gem_names.end());


  std::cout << std::endl;
  std::cout
    << "Ordinary GEMs to plot : "
    << gem_names.size()
    << std::endl;


  // ----------------------------------------------------------
  // 20 GEMs per canvas: 4 across x 5 down.
  // ----------------------------------------------------------

  const int NPADS = 20;

  int n_pages =
    (gem_names.size() + NPADS - 1) / NPADS;

  std::cout
    << "PDF pages             : "
    << n_pages
    << std::endl;


  const char *pdf =
    "tpc_gem_plateau_review.pdf";


  TCanvas *c =
    new TCanvas(
      "c_plateaus",
      "TPC GEM plateau review",
      2400,
      1500);

  c->Divide(4, 5);


  // Open multipage PDF.

  std::string pdf_open =
    std::string(pdf) + "[";

  c->Print(pdf_open.c_str());


  // Keep ROOT graphical objects alive.

  std::vector<TGraph *> graphs;
  std::vector<TLine *> lines;


  // ----------------------------------------------------------
  // Page loop.
  // ----------------------------------------------------------

  for (int page = 0;
       page < n_pages;
       ++page)
  {
    c->Clear();
    c->Divide(4, 5);

    graphs.clear();
    lines.clear();


    for (int ipad = 0;
         ipad < NPADS;
         ++ipad)
    {
      size_t index =
        page * NPADS + ipad;

      if (index >= gem_names.size())
        break;

      c->cd(ipad + 1);

      const std::string &name =
        gem_names[index];


      // ------------------------------------------------------
      // Raw N_app measurements.
      // ------------------------------------------------------

      TGraph *g =
        new TGraph(
          times[name].size(),
          times[name].data(),
          napps[name].data());

      graphs.push_back(g);

      std::string title =
        name + ";Date;N_{app}";

      g->SetTitle(title.c_str());

      g->SetMarkerStyle(20);
      g->SetMarkerSize(0.35);

      g->Draw("AP");

      g->GetXaxis()->SetTimeDisplay(1);
      g->GetXaxis()->SetTimeFormat("%m/%d");
      g->GetXaxis()->SetTimeOffset(0, "gmt");

      g->GetYaxis()->SetTitle("N_{app}");

      gPad->Update();
      
      // Get the upper edge ROOT chose automatically
      double ymax_root = gPad->GetUymax();
      
      // Round UP to next integer, then add 0.5
      double ymaxTKH = std::ceil(ymax_root) + 0.5;
      
      // Force the displayed range
      g->GetYaxis()->SetRangeUser(-0.5, ymaxTKH);
      
      double ymin = -0.5;
      double ymax = ymaxTKH;

      gPad->Update();
      

      


      // ------------------------------------------------------
      // Red beam-period boundaries.
      // ------------------------------------------------------

      double boundaries[] =
      {
        AUAU_END,
        PP_BEGIN,
        PP_END,
        OO_BEGIN
      };

      for (double x : boundaries)
      {
        TLine *line =
          new TLine(
            x,
            ymin,
            x,
            ymax);

        line->SetLineColor(kRed);
        line->SetLineStyle(2);
        line->SetLineWidth(1);

        line->Draw();

        lines.push_back(line);
      }


      // ------------------------------------------------------
      // Blue plateau determinations.
      //
      // Ordinary plateau : width 2
      // Highest plateau  : width 5
      // ------------------------------------------------------

      auto found =
        plateaus.find(name);

      if (found != plateaus.end())
      {
        for (const Plateau &p : found->second)
        {
          TLine *line =
            new TLine(
              p.begin_time,
              p.N_app_plateau,
              p.end_time,
              p.N_app_plateau);

          line->SetLineColor(kBlue);

          if (p.is_highest)
            line->SetLineColor(kGreen);
          else
            line->SetLineColor(kBlue);

          line->Draw();

          lines.push_back(line);
        }
      }


      gPad->RedrawAxis();

      // ------------------------------------------------------
      // Purple conservative integer-state intervals.
      //
      // Draw these LAST so that they sit prominently on top
      // of the historical plateau determinations.
      //
      // Purple represents the final conservative temporal
      // interpretation:
      //
      //   - blue plateau values quantized with the chosen
      //     fractional threshold
      //   - gaps assigned the larger neighboring state
      //   - first/last states extended to beam boundaries
      // ------------------------------------------------------
      
      auto purple_found =
	purple_intervals.find(name);
      
      if (purple_found != purple_intervals.end())
	{
	  for (const PurpleInterval &p :
		 purple_found->second)
	    {
	      TLine *line =
		new TLine(
			  p.begin_time,
			  (double) p.N_purple,
			  p.end_time,
			  (double) p.N_purple);
	      
	      line->SetLineColor(kViolet + 1);
	      line->SetLineWidth(1);
	      
	      line->Draw();
	      
	      lines.push_back(line);
	    }
	}
      
    }
    
    
    c->Update();

    c->Print(pdf);

    std::cout
      << "Wrote page "
      << page + 1
      << " / "
      << n_pages
      << std::endl;
  }


  // Close multipage PDF.

  std::string pdf_close =
    std::string(pdf) + "]";

  c->Print(pdf_close.c_str());


  std::cout << std::endl;
  std::cout
    << "Wrote: "
    << pdf
    << std::endl;
}
