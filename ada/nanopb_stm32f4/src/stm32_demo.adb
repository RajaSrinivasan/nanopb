with Events_Pb;
with Interfaces;
with Nanopb;
with Sample_Pb;
with Timestamp_Pb;
with System;

--  Encode and decode a Sample in a static buffer. No serial port and no
--  board: success is a linked ELF whose elaboration already checked that
--  this compiler's record layout matches the C sizeof/offsetof symbols.
procedure Stm32_Demo is
   use type Interfaces.Integer_32;
   use type Interfaces.Integer_64;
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

   declare
      Ev : aliased Events_Pb.Event;
      Back_Ev : aliased Events_Pb.Event;
      Ev_Stream : aliased Nanopb.OStream;
      Ev_Input : aliased Nanopb.IStream;
      Ev_Got : Nanopb.Size_T;
   begin
      Nanopb.Memset
        (Ev'Address, 0,
         Nanopb.Size_T (Events_Pb.Event'Object_Size / System.Storage_Unit));
      Ev.occurred := (seconds => 1_700_000_000, nanos => 125_000_000);
      Ev.has_revised := Nanopb.To_Bool (True);
      Ev.revised := (seconds => 1_700_000_001, nanos => 1);
      Ev.hops_count := 1;
      Ev.hops (0) := (seconds => 1_700_000_002, nanos => 2);
      Ev.which_when := 4;
      Ev.when_Id.scheduled := (seconds => 1_700_000_004, nanos => 4);
      Ev_Stream := Nanopb.Pb_Ostream_From_Buffer
        (Buf (Buf'First)'Address, Nanopb.Size_T (Buf'Length));
      if not Nanopb.Is_True (Nanopb.Pb_Encode
        (Ev_Stream'Access, Events_Pb.Event_Msg'Access, Ev'Address))
      then
         Halt;
      end if;
      Ev_Got := Ev_Stream.Bytes_Written;
      Ev_Input := Nanopb.Pb_Istream_From_Buffer (Buf (Buf'First)'Address, Ev_Got);
      if not Nanopb.Is_True (Nanopb.Pb_Decode
        (Ev_Input'Access, Events_Pb.Event_Msg'Access, Back_Ev'Address))
        or else Back_Ev.occurred.seconds /= 1_700_000_000
        or else Back_Ev.occurred.nanos /= 125_000_000
        or else Back_Ev.which_when /= 4
      then
         Halt;
      end if;
      if Timestamp_Pb.google_protobuf_Timestamp'Alignment /= 8 then
         Halt;
      end if;
   end;

   Halt;
end Stm32_Demo;
