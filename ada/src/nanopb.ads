with Interfaces.C;
with Interfaces.C.Extensions;
with System;

--  Nanopb runtime binding for one C profile:
--    * pb_size_t is 16 bits (PB_FIELD_32BIT is not defined)
--    * error strings are present (PB_NO_ERRMSG is not defined)
--    * no malloc (PB_ENABLE_MALLOC is not defined)
--    * no nesting counter (PB_MESSAGE_NESTING_MAX is not defined)
--    * 64-bit integer fields are enabled
--  pb_ada_abi.c rejects the other macros at C compile time, and this
--  package body rejects a pb_size_t that is not 2 bytes.
--
--  Stream parameters are anonymous access types so a stack stream can be
--  passed with 'Access. Library-level named access types cannot do that.
package Nanopb is
   pragma Elaborate_Body;

   subtype Bool is Interfaces.C.Extensions.bool;
   subtype Pb_Byte is Interfaces.Unsigned_8;
   subtype Pb_Size is Interfaces.Unsigned_16;
   subtype Int16 is Interfaces.Integer_16;
   subtype Int32 is Interfaces.Integer_32;
   subtype Int64 is Interfaces.Integer_64;
   subtype Uint32 is Interfaces.Unsigned_32;
   subtype C_Float is Interfaces.C.C_float;
   subtype C_Double is Interfaces.C.double;
   subtype Size_T is Interfaces.C.size_t;
   subtype Wire_Type is Interfaces.C.int;

   type Byte_Array is array (Natural range <>) of Pb_Byte
     with Convention => C;

   function To_Bool (V : Boolean) return Bool is
     (if V then Bool'Val (1) else Bool'Val (0));

   function Is_True (V : Bool) return Boolean is
     (Bool'Pos (V) /= 0);

   WT_Varint : constant Wire_Type := 0;
   WT_64bit  : constant Wire_Type := 1;
   WT_String : constant Wire_Type := 2;
   WT_32bit  : constant Wire_Type := 5;

   Encode_Delimited      : constant Interfaces.C.unsigned := 2;
   Encode_Nullterminated : constant Interfaces.C.unsigned := 4;
   Decode_Noinit         : constant Interfaces.C.unsigned := 1;
   Decode_Delimited      : constant Interfaces.C.unsigned := 2;
   Decode_Nullterminated : constant Interfaces.C.unsigned := 4;

   --  Opaque descriptor. Ada passes its address and never copies it.
   type Pb_Msgdesc is null record
     with Convention => C, Size => 0;

   type OStream;
   type OStream_Access is access all OStream
     with Convention => C, Storage_Size => 0;

   type OStream_Callback is access function
     (Stream : OStream_Access;
      Buf    : System.Address;
      Count  : Size_T) return Bool
     with Convention => C;

   --  pb_ostream_t for the pinned profile (errmsg present, no buffer-only change).
   type OStream is record
      Callback      : OStream_Callback;
      State         : System.Address;
      Max_Size      : Size_T;
      Bytes_Written : Size_T;
      Errmsg        : System.Address;
   end record
     with Convention => C;

   type IStream;
   type IStream_Access is access all IStream
     with Convention => C, Storage_Size => 0;

   type IStream_Callback is access function
     (Stream : IStream_Access;
      Buf    : System.Address;
      Count  : Size_T) return Bool
     with Convention => C;

   type IStream is record
      Callback   : IStream_Callback;
      State      : System.Address;
      Bytes_Left : Size_T;
      Errmsg     : System.Address;
   end record
     with Convention => C;

   --  pb_callback_t. Funcs holds one C function pointer (encode or decode).
   --  The callback is invoked with a pointer to Arg, not the value of Arg.
   type Field_Callback is record
      Funcs : System.Address;
      Arg   : System.Address;
   end record
     with Convention => C;

   function Pb_Ostream_From_Buffer
     (Buf : System.Address; Bufsize : Size_T) return OStream
     with Import, Convention => C, External_Name => "pb_ostream_from_buffer";

   function Pb_Istream_From_Buffer
     (Buf : System.Address; Msglen : Size_T) return IStream
     with Import, Convention => C, External_Name => "pb_istream_from_buffer";

   function Pb_Encode
     (Stream : access OStream;
      Fields : access constant Pb_Msgdesc;
      Src    : System.Address) return Bool
     with Import, Convention => C, External_Name => "pb_encode";

   function Pb_Encode_Ex
     (Stream : access OStream;
      Fields : access constant Pb_Msgdesc;
      Src    : System.Address;
      Flags  : Interfaces.C.unsigned) return Bool
     with Import, Convention => C, External_Name => "pb_encode_ex";

   function Pb_Decode
     (Stream : access IStream;
      Fields : access constant Pb_Msgdesc;
      Dest   : System.Address) return Bool
     with Import, Convention => C, External_Name => "pb_decode";

   function Pb_Decode_Ex
     (Stream : access IStream;
      Fields : access constant Pb_Msgdesc;
      Dest   : System.Address;
      Flags  : Interfaces.C.unsigned) return Bool
     with Import, Convention => C, External_Name => "pb_decode_ex";

   function Pb_Get_Encoded_Size
     (Size   : access Size_T;
      Fields : access constant Pb_Msgdesc;
      Src    : System.Address) return Bool
     with Import, Convention => C, External_Name => "pb_get_encoded_size";

   procedure Pb_Release
     (Fields : access constant Pb_Msgdesc;
      Dest   : System.Address)
     with Import, Convention => C, External_Name => "pb_release";

   function Pb_Encode_Tag
     (Stream       : access OStream;
      Wiretype     : Wire_Type;
      Field_Number : Uint32) return Bool
     with Import, Convention => C, External_Name => "pb_encode_tag";

   function Pb_Encode_String
     (Stream : access OStream;
      Buffer : System.Address;
      Size   : Size_T) return Bool
     with Import, Convention => C, External_Name => "pb_encode_string";

   function Pb_Read
     (Stream : access IStream;
      Buf    : System.Address;
      Count  : Size_T) return Bool
     with Import, Convention => C, External_Name => "pb_read";

   --  PB_GET_ERROR reads this address. Null when the call succeeded.
   function Errmsg (Stream : OStream) return System.Address is (Stream.Errmsg);
   function Errmsg (Stream : IStream) return System.Address is (Stream.Errmsg);

   procedure Memset
     (Dest : System.Address; Value : Interfaces.C.int; Count : Size_T)
     with Import, Convention => C, External_Name => "memset";

end Nanopb;
