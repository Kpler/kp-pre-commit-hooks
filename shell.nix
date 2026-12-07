# Set up the project with nix
# cf https://github.com/Kpler/ct-webserver#option-2-using-nix
let
  nixpkgs = builtins.fetchTarball {
    name   = "nixos-26.11";
    url    = "https://github.com/NixOS/nixpkgs/archive/refs/tags/26.11.tar.gz";
    sha256 = "10nsp2fbam3imvd36mb2h47ma0ysj963z0ipgvyv0k18pl3r9hjg";
  };

  pkgs = import nixpkgs { };
in
  pkgs.mkShell {
    buildInputs = [
      pkgs.pre-commit
      pkgs.poetry
    ];
  }
