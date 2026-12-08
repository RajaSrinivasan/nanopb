with Interfaces.C;

package body Nanopb is

   use type Interfaces.C.size_t;

   Pb_Size_Bytes : constant Interfaces.C.size_t
     with Import, Convention => C, External_Name => "nanopb_ada_pb_size_bytes";

begin
   --  uint_least16_t is 2 bytes on arm-eabi and on the usual hosted gcc.
   --  PB_FIELD_32BIT makes it 4 and is rejected by pb_ada_abi.c as well.
   if Pb_Size_Bytes /= 2 then
      raise Program_Error;
   end if;
end Nanopb;
