#include <TCanvas.h>
#include <TGraph.h>
#include <TAxis.h>
#include <TLine.h>
#include <TPad.h>

#include <algorithm>
#include <cmath>
#include <fstream>
#include <iostream>
#include <map>
#include <sstream>
#include <string>
#include <vector>


struct ModulePoint
{
  double reference_time;
  double N_app_sum;
};


struct OrangeInterval
{
  std::string beam_period;
  int orange_index;

  double begin_time;
  double end_time;

  int N_orange;
};


// ------------------------------------------------------------
// Simple CSV splitter.
//
// Neither of the module CSV files contains quoted commas.
// ------------------------------------------------------------

std::vector<std::string>
split_csv(const std::string &line)
{
  std::vector<std::string> fields;
  std::stringstream ss(line);
  std::string field;

  while (std::getline(ss, field, ','))
    fields.push_back(field);

  return fields;
}


// ------------------------------------------------------------
// Read summed module N_app measurements.
//
// Expected columns:
//
//  0 interval_index
//  1 candidate_index
//  2 begin_time
//  3 end_time
//  4 reference_time
//  5 module
//  6 N_app_G1
//  7 N_app_G2
//  8 N_app_G3
//  9 N_app_G4
// 10 N_app_sum
//
// These become the BLACK POINTS.
// ------------------------------------------------------------

std::map<std::string, std::vector<ModulePoint>>
read_module_napp(const std::string &filename)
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

  if (!std::getline(input, line))
  {
    std::cerr
      << "Empty file "
      << filename
      << std::endl;

    exit(1);
  }


  std::map<std::string, std::vector<ModulePoint>> result;


  while (std::getline(input, line))
  {
    if (line.empty())
      continue;

    auto f = split_csv(line);

    if (f.size() != 11)
    {
      std::cerr
        << "Unexpected module N_app CSV field count: "
        << f.size()
        << std::endl;

      exit(1);
    }


    ModulePoint p;

    p.reference_time =
      std::stod(f[4]);

    std::string module =
      f[5];

    p.N_app_sum =
      std::stod(f[10]);


    result[module].push_back(p);
  }


  // Ensure deterministic time ordering.

  for (auto &item : result)
  {
    std::sort(
      item.second.begin(),
      item.second.end(),
      [](const ModulePoint &a,
         const ModulePoint &b)
      {
        return
          a.reference_time <
          b.reference_time;
      });
  }


  return result;
}


// ------------------------------------------------------------
// Read module-level ORANGE integer histories.
//
// Expected columns:
//
// 0 beam_period
// 1 module
// 2 orange_index
// 3 begin_time
// 4 end_time
// 5 N_orange
// ------------------------------------------------------------

std::map<std::string, std::vector<OrangeInterval>>
read_orange_intervals(const std::string &filename)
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

  if (!std::getline(input, line))
  {
    std::cerr
      << "Empty file "
      << filename
      << std::endl;

    exit(1);
  }


  std::map<std::string, std::vector<OrangeInterval>>
    result;


  while (std::getline(input, line))
  {
    if (line.empty())
      continue;

    auto f = split_csv(line);

    if (f.size() != 6)
    {
      std::cerr
        << "Unexpected orange CSV field count: "
        << f.size()
        << std::endl;

      exit(1);
    }


    OrangeInterval p;

    p.beam_period =
      f[0];

    std::string module =
      f[1];

    p.orange_index =
      std::stoi(f[2]);

    p.begin_time =
      std::stod(f[3]);

    p.end_time =
      std::stod(f[4]);

    p.N_orange =
      std::stoi(f[5]);


    result[module].push_back(p);
  }


  return result;
}


// ============================================================

void plot_tpc_module_orange()
{
  // ----------------------------------------------------------
  // Beam-period boundaries obtained from the DAQ database.
  //
  // These are deliberately identical to those used in the
  // existing GEM review plots.
  // ----------------------------------------------------------

  const double AUAU_END =
    1765201266;

  const double PP_BEGIN =
    1765350388;

  const double PP_END =
    1768914019;

  const double OO_BEGIN =
    1769924963;


  // ----------------------------------------------------------
  // Read the two independently constructed module products.
  // ----------------------------------------------------------

  auto module_points =
    read_module_napp(
      "tpc_module_napp.csv");

  auto orange_intervals =
    read_orange_intervals(
      "tpc_module_orange_intervals.csv");


  // ----------------------------------------------------------
  // Make deterministic module list.
  // ----------------------------------------------------------

  std::vector<std::string> module_names;

  for (const auto &item : module_points)
    module_names.push_back(item.first);

  std::sort(
    module_names.begin(),
    module_names.end());


  std::cout << std::endl;

  std::cout
    << "Ordinary modules to plot : "
    << module_names.size()
    << std::endl;


  if (module_names.size() != 71)
  {
    std::cerr
      << "Expected 71 ordinary modules, found "
      << module_names.size()
      << std::endl;

    return;
  }


  // ----------------------------------------------------------
  // 20 modules per canvas: 4 across x 5 down.
  // ----------------------------------------------------------

  const int NPADS = 20;

  int n_pages =
    (module_names.size() + NPADS - 1) / NPADS;


  std::cout
    << "PDF pages                : "
    << n_pages
    << std::endl;


  const char *pdf =
    "tpc_module_orange_review.pdf";


  TCanvas *c =
    new TCanvas(
      "c_module_orange",
      "TPC module orange review",
      2400,
      1500);


  c->Divide(4, 5);


  // ----------------------------------------------------------
  // Open multipage PDF.
  // ----------------------------------------------------------

  std::string pdf_open =
    std::string(pdf) + "[";

  c->Print(pdf_open.c_str());


  // Keep graphical objects alive until each page has printed.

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

      if (index >= module_names.size())
        break;


      c->cd(ipad + 1);


      const std::string &name =
        module_names[index];


      // ------------------------------------------------------
      // BLACK POINTS:
      //
      // measured sum of N_app over G1-G4.
      // ------------------------------------------------------

      const auto &points =
        module_points[name];


      std::vector<double> x;
      std::vector<double> y;

      x.reserve(points.size());
      y.reserve(points.size());


      for (const ModulePoint &p : points)
      {
        x.push_back(
          p.reference_time);

        y.push_back(
          p.N_app_sum);
      }


      TGraph *g =
        new TGraph(
          x.size(),
          x.data(),
          y.data());


      graphs.push_back(g);


      std::string title =
        name +
        ";Date;#Sigma N_{app}";


      g->SetTitle(
        title.c_str());


      g->SetMarkerStyle(20);
      g->SetMarkerSize(0.35);


      g->Draw("AP");


      g->GetXaxis()->SetTimeDisplay(1);
      g->GetXaxis()->SetTimeFormat("%m/%d");
      g->GetXaxis()->SetTimeOffset(0, "gmt");

      g->GetYaxis()->SetTitle(
        "#Sigma N_{app}");


      gPad->Update();


      // ------------------------------------------------------
      // Preserve the same y-axis philosophy as the GEM plots.
      //
      // Let ROOT see all black measurements first, then round
      // the automatically selected upper range upward.
      // ------------------------------------------------------

      double ymax_root =
        gPad->GetUymax();

      double ymaxTKH =
        std::ceil(ymax_root) + 0.5;

      double ymin =
        -0.5;

      double ymax =
        ymaxTKH;


      g->GetYaxis()->SetRangeUser(
        ymin,
        ymax);


      gPad->Update();


      // ------------------------------------------------------
      // RED beam-period boundaries.
      // ------------------------------------------------------

      double boundaries[] =
      {
        AUAU_END,
        PP_BEGIN,
        PP_END,
        OO_BEGIN
      };


      for (double xpos : boundaries)
      {
        TLine *line =
          new TLine(
            xpos,
            ymin,
            xpos,
            ymax);


        line->SetLineColor(kRed);
        line->SetLineStyle(2);
        line->SetLineWidth(1);

        line->Draw();

        lines.push_back(line);
      }


      // ------------------------------------------------------
      // ORANGE module-level integer-state history.
      //
      // This is simply:
      //
      //   N_orange =
      //       N_purple(G1)
      //     + N_purple(G2)
      //     + N_purple(G3)
      //     + N_purple(G4)
      //
      // No additional interpretation is performed here.
      // ------------------------------------------------------

      auto found =
        orange_intervals.find(name);


      if (found != orange_intervals.end())
      {
        for (const OrangeInterval &p :
             found->second)
        {
          TLine *line =
            new TLine(
              p.begin_time,
              (double) p.N_orange,
              p.end_time,
              (double) p.N_orange);


          line->SetLineColor(
            kOrange + 7);

          line->SetLineWidth(2);

          line->Draw();

          lines.push_back(line);
        }
      }


      // Put axes back on top.

      gPad->RedrawAxis();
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


  // ----------------------------------------------------------
  // Close multipage PDF.
  // ----------------------------------------------------------

  std::string pdf_close =
    std::string(pdf) + "]";

  c->Print(pdf_close.c_str());


  std::cout << std::endl;

  std::cout
    << "Wrote: "
    << pdf
    << std::endl;
}
