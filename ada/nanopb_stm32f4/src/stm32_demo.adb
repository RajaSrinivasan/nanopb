with Nanopb;
with Sample_Pb;
with System;

--  Encode and decode a Sample in a static buffer. No serial port and no
--  board: success is a linked ELF whose elaboration already checked that
--  this compiler's record layout matches the C sizeof/offsetof symbols.
procedure Stm32_Demo is
   use type Nanopb.Bool;
   use type Nanopb.Int32;
   use type Nanopb.Pb_Size;
   use type Nanopb.Size_T;

   Buf    : Nanopb.Byte_Array (0 .. 255) := [others => 0];
   Msg    : aliased Sample_Pb.Sample;
   Back   : aliased Sample_Pb.Sample;
   Stream : aliased Nanopb.OStream;
   Input  : aliased Nanopb.IStream;
   Got    : Nanopb.Size_T;

   procedure Halt is
   begin
      loop
         null;
      end loop;
   end Halt;
begin
   Nanopb.Memset
     (Msg'Address, 0,
      Nanopb.Size_T (Sample_Pb.Sample'Object_Size / System.Storage_Unit));
   Msg.id := 42;
   Msg.which_reading := 9;
   Msg.reading.volts := 3.25;
   Msg.unit_Value := Sample_Pb.Unit_UNIT_RAW;
   Msg.samples_count := 1;
   Msg.samples (0) := 7;
   Msg.payload.size := 1;
   Msg.payload.bytes (0) := 16#5A#;
   Msg.mac := [1, 2, 3, 4, 5, 6];
   Msg.flags := [1, 0, 0];
   Msg.origin := (x => 1, y => 2);

   Stream := Nanopb.Pb_Ostream_From_Buffer
     (Buf (Buf'First)'Address, Nanopb.Size_T (Buf'Length));
   if not Nanopb.Is_True (Nanopb.Pb_Encode
     (Stream'Access, Sample_Pb.Sample_Msg'Access, Msg'Address))
   then
      Halt;
   end if;
   Got := Stream.Bytes_Written;
   if Got = 0 then
      Halt;
   end if;

   Input := Nanopb.Pb_Istream_From_Buffer (Buf (Buf'First)'Address, Got);
   if not Nanopb.Is_True (Nanopb.Pb_Decode
     (Input'Access, Sample_Pb.Sample_Msg'Access, Back'Address))
   then
      Halt;
   end if;
   if Back.id /= 42 or else Back.which_reading /= 9 or else Back.samples (0) /= 7 then
      Halt;
   end if;

   Halt;
end Stm32_Demo;
