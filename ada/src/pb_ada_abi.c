/* Profile gate for the Ada binding.
 * Compiled by the same gprbuild invocation as pb_encode.c / the .pb.c,
 * so a mismatched -D fails the build instead of packing the wrong offsets.
 */
#include <stddef.h>
#include "pb.h"

#ifdef PB_FIELD_32BIT
#error nanopb Ada runtime requires 16-bit pb_size_t; do not define PB_FIELD_32BIT
#endif
#ifdef PB_NO_ERRMSG
#error nanopb Ada runtime includes pb_ostream_t.errmsg; do not define PB_NO_ERRMSG
#endif
#ifdef PB_ENABLE_MALLOC
#error nanopb Ada runtime does not use the heap; do not define PB_ENABLE_MALLOC
#endif
#ifdef PB_MESSAGE_NESTING_MAX
#error nanopb Ada runtime istream has no depth field; do not define PB_MESSAGE_NESTING_MAX
#endif
#ifdef PB_WITHOUT_64BIT
#error nanopb Ada runtime is built with 64-bit field support; do not define PB_WITHOUT_64BIT
#endif

const size_t nanopb_ada_pb_size_bytes = sizeof(pb_size_t);
