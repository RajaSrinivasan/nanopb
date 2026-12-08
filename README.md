Nanopb - Protocol Buffers for Embedded Systems
==============================================

![Latest change](https://github.com/nanopb/nanopb/actions/workflows/trigger_on_code_change.yml/badge.svg)
![Weekly build](https://github.com/nanopb/nanopb/actions/workflows/trigger_on_schedule.yml/badge.svg)

Nanopb is a small code-size Protocol Buffers implementation in ansi C. It is
especially suitable for use in microcontrollers, but fits any memory
restricted system.

* **Homepage:** https://jpa.kapsi.fi/nanopb/
* **Git repository:** https://github.com/nanopb/nanopb/
* **Documentation:** https://jpa.kapsi.fi/nanopb/docs/
* **Forum:** https://groups.google.com/forum/#!forum/nanopb
* **Stable version downloads:** https://jpa.kapsi.fi/nanopb/download/
* **Pre-release binary packages:** https://github.com/nanopb/nanopb/actions/workflows/binary_packages.yml


Using the nanopb library
------------------------
To use the nanopb library, you need to do two things:

1. Compile your .proto files for nanopb, using `protoc`.
2. Include *pb_encode.c*, *pb_decode.c* and *pb_common.c* in your project.

The easiest way to get started is to study the project in "examples/simple".
It contains a Makefile, which should work directly under most Linux systems.
However, for any other kind of build system, see the manual steps in
README.txt in that folder.


Generating the headers
----------------------
Protocol Buffers messages are defined in a `.proto` file, which follows a standard
format that is compatible with all Protocol Buffers libraries. To use it with nanopb,
you need to generate `.pb.c` and `.pb.h` files from it:

    python generator/nanopb_generator.py myprotocol.proto  # For source checkout
    generator-bin/nanopb_generator myprotocol.proto        # For binary package

(Note: For instructions for nanopb-0.3.9.x and older, see the documentation
of that particular version [here](https://github.com/nanopb/nanopb/blob/maintenance_0.3/README.md))

The binary packages for Windows, Linux and Mac OS X should contain all necessary
dependencies, including Python, python-protobuf library and protoc. If you are
using a git checkout or a plain source distribution, you will need to install
Python separately. Once you have Python, you can install the other dependencies
with `pip install --upgrade protobuf grpcio-tools`.

You can further customize the header generation by creating an `.options` file.
See [documentation](https://jpa.kapsi.fi/nanopb/docs/concepts.html#modifying-generator-behaviour) for details.


Using nanopb from Ada
---------------------
Ada code can call `pb_encode` / `pb_decode` directly. There is no C shim.
`--ada-spec` writes a package of `Convention => C` records (same field order as
the `.h`, including `has_`, `_count`, bytes records, `char_array` strings, and
oneof as `which_` plus `Unchecked_Union`) and imports each `Foo_msg` descriptor.
The `.pb.c` also exports `Foo_c_size` / `Foo_c_off_*`, and the Ada package body
checks `'Object_Size` and component addresses against those symbols at elaboration.

```
python3 generator/nanopb_generator.py --ada-spec -D generated my.proto
# protoc plugin:
protoc --plugin=protoc-gen-nanopb=generator/protoc-gen-nanopb \
    --nanopb_opt=--ada-spec --nanopb_out=generated my.proto
```

The supported profile is static allocation (`type:FT_STATIC` in the `.options`
file, with `max_size` / `max_count`) plus `FT_CALLBACK` fields stored as
`pb_callback_t`. The generator rejects `FT_POINTER`, `packed_struct`,
`packed_enum`, and extension ranges. `PB_FIELD_32BIT`, `PB_NO_ERRMSG`,
`PB_ENABLE_MALLOC`, `PB_MESSAGE_NESTING_MAX`, and `PB_WITHOUT_64BIT` are
rejected when the runtime C file `ada/src/pb_ada_abi.c` is compiled, because
they change struct layout. `which_<oneof>` is the protobuf tag number. The
`Unchecked_Union` discriminant is not stored. Give strings and bytes a bound
(`max_size` includes the terminating NUL). A component whose name matches its
type (`unit` / `Unit`) is emitted as `unit_Value` because Ada names are
case-insensitive. That rename is local to the record. Message and enum type
names are not given a private suffix: both files compute the same Ada name
from the C type (`google_protobuf_Timestamp`, or `Type_Id` when the C name is
the keyword `type`). If that name is already used in the package, generation
stops with an error instead of inventing a different name.

A field whose type lives in another `.proto` is `Package.Type`. The package
name is the other file's basename (`timestamp.proto` → `Timestamp_Pb`).
Generate that file with `--ada-spec` too, or the `with` will not resolve.
`google.protobuf.Timestamp` is the usual case: every record that carries one
embeds the same 16-byte struct (`int64 seconds` at 0, `int32 nanos` at 8,
alignment 8 on both the host and Cortex-M4). Proto2 `required` has no `has_`
flag; `optional` does; `repeated` needs `max_count`; a oneof stores the tag
in `which_`. None of that changes the timestamp wire format. The generated
`timestamp.pb.*` and `timestamp_pb.ad*` files are committed under
`ada/generated` (including `google/protobuf/timestamp.pb.h`, which is the
include path nanopb emits). Rebuild them with `--ada-spec` when nanopb or
`timestamp.proto` changes; `alr build` does not run protoc.

Two Alire crates share `ada/src` (the runtime binding) and `ada/generated`
(the sample message). Each builds with `alr build`:

* `ada/nanopb_host` — native GNAT, full runtime. `alr run` encodes and decodes
  a sample (oneof, bytes, fixed array, enum, nested message, callback) and
  checks the bytes against the C library.
* `ada/nanopb_stm32f4` — `Target = arm-eabi`, `Runtime = light-stm32f4`, C
  compiled with that toolchain's `arm-eabi-gcc -std=c11` and no malloc. The
  example encodes and decodes into a static buffer. It links to an ELF; it
  does not need a board. `light-stm32f4` is the hard-float Cortex-M4 runtime
  used with [Ada Drivers Library](https://github.com/AdaCore/Ada_Drivers_Library).
  An ADL project can compile the same `ada/src` and generated sources with its
  own runtime instead of building this crate.

Toolchains (once per machine):

```
alr toolchain --select gnat_native=14.2.1 gprbuild=25.0.1
cd ada/nanopb_host && alr build && alr run
cd ada/nanopb_stm32f4 && alr build
```

The STM32F4 crate depends on `gnat_arm_elf=14.2.1`, which `alr build` downloads.
`arm-eabi-gcc` defaults to `-fshort-enums`, which makes a nanopb enum 1 byte
while the Ada type is 4 (`for Enum'Size use 32`). Without `-fno-short-enums`,
`which_reading` in the sample message moves from offset 76 to 74 even though
`sizeof` stays 120. The STM32F4 project passes `-fno-short-enums`, and the
generated `.pb.c` static-asserts the enum size. Keep that flag if you compile
the C sources yourself. The light runtime itself is built with short enums, so
the link prints a warning about 32-bit enums in the nanopb objects. The
message records still match the Ada specification.
`memcpy` and `memset` come from the light runtime's libgnat. `pb_decode`
also calls `strcmp` on error strings; `ada/src/pb_ada_libc.c` provides that
for the STM32F4 crate, which links with `-nolibc`. Do not define
`PB_ENABLE_MALLOC`. Compare `'Object_Size` to `sizeof`, not `'Size`:
`'Size` omits trailing padding.


Running the tests
-----------------
If you want to perform further development of the nanopb core, or to verify
its functionality using your compiler and platform, you'll want to run the
test suite. The build rules for the test suite are implemented using Scons,
so you need to have that installed (ex: `sudo apt install scons` or `pip install scons`).
To run the tests:

    cd tests
    scons

This will show the progress of various test cases. If the output does not
end in an error, the test cases were successful.

Note: Mac OS X by default aliases 'clang' as 'gcc', while not actually
supporting the same command line options as gcc does. To run tests on
Mac OS X, use: `scons CC=clang CXX=clang++`. Same way can be used to run
tests with different compilers on any platform.

For embedded platforms, there is currently support for running the tests
on STM32 discovery board and [simavr](https://github.com/buserror/simavr)
AVR simulator. Use `scons PLATFORM=STM32` and `scons PLATFORM=AVR` to run
these tests.


Build systems and integration
-----------------------------
Nanopb C code itself is designed to be portable and easy to build
on any platform. Often the bigger hurdle is running the generator which
takes in the `.proto` files and outputs `.pb.c` definitions.

There exist build rules for several systems:

* **Makefiles**: `extra/nanopb.mk`, see `examples/simple`
* **CMake**: `extra/FindNanopb.cmake`, see `examples/cmake`
* **SCons**: `tests/site_scons` (generator only)
* **Bazel**: `BUILD.bazel` in source root
* **Conan**: `conanfile.py` in source root
* **Meson**: `meson.build` in source root
* **PlatformIO**: https://platformio.org/lib/show/431/Nanopb
* **PyPI/pip**: https://pypi.org/project/nanopb/
* **vcpkg**: https://vcpkg.io/en/package/nanopb

And also integration to platform interfaces:

* **Arduino**: http://platformio.org/lib/show/1385/nanopb-arduino
* **Zephyr**: https://docs.zephyrproject.org/latest/services/serialization/nanopb.html

