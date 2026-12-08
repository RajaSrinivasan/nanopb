with Nanopb;
with System;

package Note_Support is
   function Encode (Buf : System.Address; Cap : Nanopb.Size_T) return Nanopb.Size_T;
   function Decode (Buf : System.Address; Len : Nanopb.Size_T) return Boolean;
end Note_Support;
