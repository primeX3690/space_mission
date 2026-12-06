# Dependency-free build (g++ + make). On Windows use `python tools/build_native.py` instead.
CXX      ?= g++
CXXFLAGS ?= -std=c++17 -O2 -Wall -Wextra -fPIC
INC       = -Iphysics_orbital_engine/include -Ibridges
SRC       = $(wildcard physics_orbital_engine/src/*.cpp)
OBJ       = $(patsubst physics_orbital_engine/src/%.cpp,build/%.o,$(SRC))
LIB       = build/libastro_capi.so

.PHONY: all lib selftest hal test-py test-all clean traceability reports
all: lib selftest hal

build:
	mkdir -p build

build/%.o: physics_orbital_engine/src/%.cpp | build
	$(CXX) $(CXXFLAGS) $(INC) -c $< -o $@

$(LIB): $(OBJ) bridges/cpp_api.cpp | build
	$(CXX) $(CXXFLAGS) $(INC) -shared -o $@ bridges/cpp_api.cpp $(OBJ)

lib: $(LIB)

build/physics_selftest: $(OBJ) physics_orbital_engine/tests/selftest.cpp | build
	$(CXX) $(CXXFLAGS) $(INC) -o $@ physics_orbital_engine/tests/selftest.cpp $(OBJ)

selftest: build/physics_selftest
	./build/physics_selftest

build/hal_selftest: flight_hal/src/simulated_hal.cpp flight_hal/tests/hal_selftest.cpp | build
	$(CXX) $(CXXFLAGS) -Iflight_hal/include -o $@ flight_hal/src/simulated_hal.cpp flight_hal/tests/hal_selftest.cpp

hal: build/hal_selftest
	./build/hal_selftest

test-py:
	python3 -m unittest discover -s tests -t . -p "test_*.py"

test-all: all test-py

traceability:
	python3 tools/check_traceability.py

reports:
	python3 tools/generate_report.py --all

clean:
	rm -rf build reports
