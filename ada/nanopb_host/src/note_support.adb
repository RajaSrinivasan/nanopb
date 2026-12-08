with Ada.Unchecked_Conversion;
with Interfaces.C;
with Sample_Pb;

package body Note_Support is

   use type Nanopb.Bool;
   use type Nanopb.Size_T;
   use type Interfaces.C.char;

   type Encode_Fn is access function
     (Stream : Nanopb.OStream_Access;
      Field  : System.Address;
      Arg    : System.Address) return Nanopb.Bool
     with Convention => C;

   type Decode_Fn is access function
     (Stream : Nanopb.IStream_Access;
      Field  : System.Address;
      Arg    : System.Address) return Nanopb.Bool
     with Convention => C;

   type Addr_Ptr is access all System.Address
     with Convention => C, Storage_Size => 0;

   function Encode_To_Addr is new Ada.Unchecked_Conversion (Encode_Fn, System.Address);
   function Decode_To_Addr is new Ada.Unchecked_Conversion (Decode_Fn, System.Address);
   function To_Addr_Ptr is new Ada.Unchecked_Conversion (System.Address, Addr_Ptr);

   Hi : aliased constant Interfaces.C.char_array := Interfaces.C.To_C ("hi");
   Decoded : aliased Interfaces.C.char_array (0 .. 3) := [others => Interfaces.C.nul];

   function Encode_Text
     (Stream : Nanopb.OStream_Access;
      Field  : System.Address;
      Arg    : System.Address) return Nanopb.Bool
     with Convention => C;

   function Encode_Text
     (Stream : Nanopb.OStream_Access;
      Field  : System.Address;
      Arg    : System.Address) return Nanopb.Bool
   is
      pragma Unreferenced (Field);
      User : constant System.Address := To_Addr_Ptr (Arg).all;
   begin
      if not Nanopb.Is_True (Nanopb.Pb_Encode_Tag (Stream, Nanopb.WT_String, 1)) then
         return Nanopb.To_Bool (False);
      end if;
      return Nanopb.Pb_Encode_String (Stream, User, 2);
   end Encode_Text;

   function Decode_Text
     (Stream : Nanopb.IStream_Access;
      Field  : System.Address;
      Arg    : System.Address) return Nanopb.Bool
     with Convention => C;

   function Decode_Text
     (Stream : Nanopb.IStream_Access;
      Field  : System.Address;
      Arg    : System.Address) return Nanopb.Bool
   is
      pragma Unreferenced (Field, Arg);
   begin
      Decoded := [others => Interfaces.C.nul];
      if Stream.Bytes_Left /= 2 then
         return Nanopb.To_Bool (False);
      end if;
      return Nanopb.Pb_Read (Stream, Decoded'Address, 2);
   end Decode_Text;

   function Encode (Buf : System.Address; Cap : Nanopb.Size_T) return Nanopb.Size_T is
      Msg    : aliased Sample_Pb.Note;
      Stream : aliased Nanopb.OStream := Nanopb.Pb_Ostream_From_Buffer (Buf, Cap);
   begin
      Msg.text.Funcs := Encode_To_Addr (Encode_Text'Access);
      Msg.text.Arg := Hi'Address;
      if not Nanopb.Is_True
        (Nanopb.Pb_Encode (Stream'Access, Sample_Pb.Note_Msg'Access, Msg'Address))
      then
         return 0;
      end if;
      return Stream.Bytes_Written;
   end Encode;

   function Decode (Buf : System.Address; Len : Nanopb.Size_T) return Boolean is
      Msg    : aliased Sample_Pb.Note;
      Stream : aliased Nanopb.IStream := Nanopb.Pb_Istream_From_Buffer (Buf, Len);
      H      : constant Interfaces.C.char := Interfaces.C.To_C ("h") (0);
      I      : constant Interfaces.C.char := Interfaces.C.To_C ("i") (0);
   begin
      Msg.text.Funcs := Decode_To_Addr (Decode_Text'Access);
      Msg.text.Arg := System.Null_Address;
      if not Nanopb.Is_True
        (Nanopb.Pb_Decode (Stream'Access, Sample_Pb.Note_Msg'Access, Msg'Address))
      then
         return False;
      end if;
      return Decoded (0) = H and then Decoded (1) = I
        and then Decoded (2) = Interfaces.C.nul;
   end Decode;

end Note_Support;
