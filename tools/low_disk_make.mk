# SPDX-License-Identifier: GPL-3.0-or-later
# Optional GNU make prelude via MAKEFILES: compile without large PCH caches.
# Verilator/runtime sources and generated C++ stay unmodified. Preserve their
# declared CXXFLAGS/CPPFLAGS and the standard fast-object optimization flags.
override VM_DEFAULT_RULES = 0
%.o: %.cpp
	$(OBJCACHE) $(CXX) $(OPT_FAST) $(CXXFLAGS) $(CPPFLAGS) -c -o $@ $<
