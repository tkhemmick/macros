#include <TFile.h>
#include <TTree.h>

#include <fstream>
#include <iostream>
#include <sstream>
#include <string>
#include <vector>


void make_tpc_gem_napp_root()
{
  const char* input_file  = "tpc_gem_napp.csv";
  const char* output_file = "tpc_gem_napp.root";

  std::ifstream in(input_file);

  if (!in)
  {
    std::cerr << "Could not open " << input_file << std::endl;
    return;
  }

  TFile* fout = TFile::Open(output_file, "RECREATE");

  if (!fout || fout->IsZombie())
  {
    std::cerr << "Could not create " << output_file << std::endl;
    return;
  }

  TTree* tree = new TTree(
      "gem",
      "TPC GEM standby apparent dead-stripe history");

  int interval_index;
  int candidate_index;

  Long64_t begin_time;
  Long64_t end_time;
  Long64_t reference_time;

  std::string ch_name;
  std::string side;
  int sector;
  std::string rmodule;
  std::string layer;

  double VMon_V;
  double IMon_uA;
  double G_app_uS;
  double N_app;

  int ground_path_exception;

  tree->Branch("interval_index", &interval_index);
  tree->Branch("candidate_index", &candidate_index);

  tree->Branch("begin_time", &begin_time);
  tree->Branch("end_time", &end_time);
  tree->Branch("reference_time", &reference_time);

  tree->Branch("ch_name", &ch_name);
  tree->Branch("side", &side);
  tree->Branch("sector", &sector);
  tree->Branch("rmodule", &rmodule);
  tree->Branch("layer", &layer);

  tree->Branch("VMon_V", &VMon_V);
  tree->Branch("IMon_uA", &IMon_uA);
  tree->Branch("G_app_uS", &G_app_uS);
  tree->Branch("N_app", &N_app);

  tree->Branch("ground_path_exception",
               &ground_path_exception);

  std::string line;

  // Skip CSV header.
  std::getline(in, line);

  Long64_t nrows = 0;

  while (std::getline(in, line))
  {
    if (line.empty()) continue;

    std::stringstream ss(line);
    std::string field;
    std::vector<std::string> fields;

    while (std::getline(ss, field, ','))
    {
      fields.push_back(field);
    }

    if (fields.size() != 15)
    {
      std::cerr
          << "Unexpected number of CSV fields on row "
          << nrows + 2
          << ": " << fields.size()
          << std::endl;

      fout->Close();
      return;
    }

    interval_index  = std::stoi(fields[0]);
    candidate_index = std::stoi(fields[1]);

    begin_time     = std::stoll(fields[2]);
    end_time       = std::stoll(fields[3]);
    reference_time = std::stoll(fields[4]);

    ch_name = fields[5];
    side    = fields[6];
    sector  = std::stoi(fields[7]);
    rmodule = fields[8];
    layer   = fields[9];

    VMon_V   = std::stod(fields[10]);
    IMon_uA  = std::stod(fields[11]);
    G_app_uS = std::stod(fields[12]);
    N_app    = std::stod(fields[13]);

    ground_path_exception = std::stoi(fields[14]);

    tree->Fill();
    ++nrows;
  }

  fout->cd();
  tree->Write();
  fout->Close();

  std::cout << std::endl;
  std::cout << "TPC GEM ROOT BUILD COMPLETE" << std::endl;
  std::cout << "---------------------------" << std::endl;
  std::cout << "rows written : " << nrows << std::endl;
  std::cout << "output       : " << output_file << std::endl;
}
