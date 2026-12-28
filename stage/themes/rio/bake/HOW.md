1. Put the heights, land cover and map named in `../CREDITS.md` into `$RIO/dem`, `$RIO/cover` and `$RIO/osm`, make `$RIO/bake`, and `export RIO`.
2. `python3 world.py && python3 fine.py && g++ -O3 -march=native -ffast-math -fopenmp -o $RIO/bake.bin bake.cpp && $RIO/bake.bin 8192 1536 4 && python3 statue.py && python3 leaves.py && python3 noise.py && python3 pack.py`
