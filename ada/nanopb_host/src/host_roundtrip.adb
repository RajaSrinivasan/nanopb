with Ada.Command_Line;
with Ada.Streams;
with Ada.Text_IO;
with Interfaces.C;
with Events_Pb;
with Log_Pb;
with Nanopb;
with Note_Support;
with Sample_Pb;
with Timestamp_Pb;
with System;

procedure Host_Roundtrip is
   use Ada.Streams;
   use Ada.Text_IO;
   use type Nanopb.Bool;
   use type Nanopb.Int16;
   use type Nanopb.Int32;
   use type Nanopb.Int64;
   use type Nanopb.Pb_Byte;
   use type Nanopb.Pb_Size;
   use type Nanopb.Size_T;
   use type Nanopb.Uint32;
   use type Nanopb.C_Float;
   use type Nanopb.C_Double;
   use type Nanopb.Byte_Array;
   use type Sample_Pb.Unit;
   use type Sample_Pb.Sample_samples_Array;
   use type Sample_Pb.Sample_flags_Array;
   use type Interfaces.C.char;
   use type Interfaces.C.char_array;
   use type Interfaces.C.int;
   use type Interfaces.C.size_t;

   Failures : Natural := 0;

   procedure Fail (Msg : String) is
   begin
      Put_Line ("FAIL: " & Msg);
      Failures := Failures + 1;
   end Fail;

   procedure Fill (Msg : out Sample_Pb.Sample; Ticks : Boolean) is
      Name : constant Interfaces.C.char_array := Interfaces.C.To_C ("probe");
   begin
      Nanopb.Memset
        (Msg'Address, 0,
         Nanopb.Size_T (Sample_Pb.Sample'Object_Size / System.Storage_Unit));
      Msg.id := 42;
      Msg.has_name := Nanopb.To_Bool (True);
      Msg.name (0 .. Name'Length - 1) := Name;
      Msg.has_active := Nanopb.To_Bool (True);
      Msg.active := Nanopb.To_Bool (True);
      Msg.samples_count := 3;
      Msg.samples := [10, -2, 7, 0];
      Msg.payload.size := 4;
      Msg.payload.bytes (0 .. 3) := [1, 2, 3, 4];
      Msg.mac := [16#AA#, 16#BB#, 16#CC#, 16#DD#, 16#EE#, 16#FF#];
      Msg.has_temperature := Nanopb.To_Bool (True);
      Msg.temperature := 21.5;
      Msg.unit_Value := Sample_Pb.Unit_UNIT_CELSIUS;
      Msg.flags := [9, 8, 7];
      Msg.origin := (x => 100, y => -5);
      Msg.has_gain := Nanopb.To_Bool (True);
      Msg.gain := 12;
      if Ticks then
         Msg.which_reading := 10;
         Msg.reading.ticks := 99;
      else
         Msg.which_reading := 9;
         Msg.reading.volts := 3.25;
      end if;
   end Fill;

   function Matches (Msg : Sample_Pb.Sample) return Boolean is
      Expected : constant Interfaces.C.char_array := Interfaces.C.To_C ("probe");
   begin
      if Msg.id /= 42
        or else not Nanopb.Is_True (Msg.has_name)
        or else Msg.name (0 .. Expected'Length - 1) /= Expected
        or else not Nanopb.Is_True (Msg.has_active)
        or else not Nanopb.Is_True (Msg.active)
        or else Msg.samples_count /= 3
        or else Msg.samples (0) /= 10
        or else Msg.samples (1) /= -2
        or else Msg.samples (2) /= 7
        or else Msg.payload.size /= 4
        or else Msg.payload.bytes (0 .. 3) /= [1, 2, 3, 4]
        or else Msg.mac /= [16#AA#, 16#BB#, 16#CC#, 16#DD#, 16#EE#, 16#FF#]
        or else not Nanopb.Is_True (Msg.has_temperature)
        or else Msg.temperature /= 21.5
        or else Msg.unit_Value /= Sample_Pb.Unit_UNIT_CELSIUS
        or else Msg.flags /= [9, 8, 7]
        or else Msg.origin.x /= 100
        or else Msg.origin.y /= -5
        or else not Nanopb.Is_True (Msg.has_gain)
        or else Msg.gain /= 12
      then
         return False;
      end if;
      if Msg.which_reading = 9 then
         return Msg.reading.volts = 3.25;
      elsif Msg.which_reading = 10 then
         return Msg.reading.ticks = 99;
      else
         return False;
      end if;
   end Matches;

   function C_Encode_Sample
     (Buf : System.Address; Cap : Nanopb.Size_T; Ticks : Interfaces.C.int)
      return Nanopb.Size_T
     with Import, Convention => C, External_Name => "c_encode_sample";

   function C_Check_Sample
     (Buf : System.Address; Len : Nanopb.Size_T; Ticks : Interfaces.C.int)
      return Interfaces.C.int
     with Import, Convention => C, External_Name => "c_check_sample";

   procedure Report_Sizes is
      function Img (V : Interfaces.C.size_t) return String is
         N : constant Natural := Natural (V);
      begin
         return N'Image;
      end Img;
   begin
      Put_Line ("LAYOUT Unit_c_size" & Img (Sample_Pb.Unit_C_Size));
      Put_Line ("LAYOUT Empty_c_size" & Img (Sample_Pb.Empty_C_Size));
      Put_Line ("LAYOUT Point_c_size" & Img (Sample_Pb.Point_C_Size));
      Put_Line ("LAYOUT Sample_payload_t_c_size" & Img (Sample_Pb.Sample_payload_t_C_Size));
      Put_Line ("LAYOUT Sample_payload_t_c_off_bytes" & Img (Sample_Pb.Sample_payload_t_C_Off_Bytes));
      Put_Line ("LAYOUT Sample_c_size" & Img (Sample_Pb.Sample_C_Size));
      Put_Line ("LAYOUT Sample_c_off_id" & Img (Sample_Pb.Sample_C_Off_id));
      Put_Line ("LAYOUT Sample_c_off_mac" & Img (Sample_Pb.Sample_C_Off_mac));
      Put_Line ("LAYOUT Sample_c_off_which_reading" & Img (Sample_Pb.Sample_C_Off_which_reading));
      Put_Line ("LAYOUT Sample_c_off_reading" & Img (Sample_Pb.Sample_C_Off_reading));
      Put_Line ("LAYOUT Sample_c_off_gain" & Img (Sample_Pb.Sample_C_Off_gain));
      Put_Line ("LAYOUT Note_c_size" & Img (Sample_Pb.Note_C_Size));
      Put_Line ("LAYOUT Timestamp_c_size" & Img (Timestamp_Pb.google_protobuf_Timestamp_C_Size));
      Put_Line ("LAYOUT Timestamp_off_seconds" &
        Img (Timestamp_Pb.google_protobuf_Timestamp_C_Off_seconds));
      Put_Line ("LAYOUT Timestamp_off_nanos" &
        Img (Timestamp_Pb.google_protobuf_Timestamp_C_Off_nanos));
      Put_Line ("LAYOUT Sample_object_bytes" &
        Integer'Image (Sample_Pb.Sample'Object_Size / System.Storage_Unit));
      Put_Line ("LAYOUT Sample_value_bytes" &
        Integer'Image (Sample_Pb.Sample'Size / System.Storage_Unit));
   end Report_Sizes;

   procedure Round_Trip (Ticks : Boolean) is
      Buf   : Stream_Element_Array (1 .. 256) := [others => 0];
      C_Buf : Stream_Element_Array (1 .. 256) := [others => 0];
      Msg   : aliased Sample_Pb.Sample;
      Stream : aliased Nanopb.OStream;
      Got, C_Len, Sized : Nanopb.Size_T := 0;
      Sized_Slot : aliased Nanopb.Size_T := 0;
      Flag : constant Interfaces.C.int := (if Ticks then 1 else 0);
      Label : constant String := (if Ticks then "ticks" else "volts");
   begin
      Fill (Msg, Ticks);
      Stream := Nanopb.Pb_Ostream_From_Buffer
        (Buf (Buf'First)'Address, Nanopb.Size_T (Buf'Length));
      if not Nanopb.Is_True (Nanopb.Pb_Encode
        (Stream'Access, Sample_Pb.Sample_Msg'Access, Msg'Address))
      then
         Fail (Label & " ada encode");
         return;
      end if;
      Got := Stream.Bytes_Written;

      if not Nanopb.Is_True (Nanopb.Pb_Get_Encoded_Size
        (Sized_Slot'Access, Sample_Pb.Sample_Msg'Access, Msg'Address))
        or else Sized_Slot /= Got
      then
         Fail (Label & " encoded size mismatch");
      end if;
      Sized := Sized_Slot;

      C_Len := C_Encode_Sample
        (C_Buf (C_Buf'First)'Address, Nanopb.Size_T (C_Buf'Length), Flag);
      if C_Len = 0 or else C_Len /= Got then
         Fail (Label & " length ada" & Got'Image & " c" & C_Len'Image);
         return;
      end if;
      for I in 1 .. Stream_Element_Offset (C_Len) loop
         if Buf (I) /= C_Buf (I) then
            Fail (Label & " byte" & I'Image & " differs from C");
            return;
         end if;
      end loop;

      if C_Check_Sample (Buf (Buf'First)'Address, Got, Flag) /= 0 then
         Fail (Label & " C rejected Ada bytes");
      end if;

      declare
         Decoded : aliased Sample_Pb.Sample;
         Input   : aliased Nanopb.IStream :=
           Nanopb.Pb_Istream_From_Buffer (C_Buf (C_Buf'First)'Address, C_Len);
      begin
         if not Nanopb.Is_True (Nanopb.Pb_Decode
           (Input'Access, Sample_Pb.Sample_Msg'Access, Decoded'Address))
           or else not Matches (Decoded)
         then
            Fail (Label & " Ada decode of C bytes");
         end if;
      end;

      declare
         Dbuf : Stream_Element_Array (1 .. 256) := [others => 0];
         Dstream : aliased Nanopb.OStream :=
           Nanopb.Pb_Ostream_From_Buffer
             (Dbuf (Dbuf'First)'Address, Nanopb.Size_T (Dbuf'Length));
      begin
         if not Nanopb.Is_True (Nanopb.Pb_Encode_Ex
           (Dstream'Access, Sample_Pb.Sample_Msg'Access, Msg'Address,
            Nanopb.Encode_Delimited))
           or else Dstream.Bytes_Written /= Got + 1
           or else Stream_Element'Pos (Dbuf (1)) /= Natural (Got)
         then
            Fail (Label & " delimited framing");
         end if;
      end;

      Put_Line (Label & " wire" & Got'Image & " matches C (sized" & Sized'Image & ")");
   end Round_Trip;

   function C_Encode_Log
     (Buf : System.Address; Cap : Nanopb.Size_T) return Nanopb.Size_T
     with Import, Convention => C, External_Name => "c_encode_log";

   function C_Check_Log
     (Buf : System.Address; Len : Nanopb.Size_T) return Interfaces.C.int
     with Import, Convention => C, External_Name => "c_check_log";

   procedure Timestamp_Round_Trip is
      Buf   : Stream_Element_Array (1 .. 512) := [others => 0];
      C_Buf : Stream_Element_Array (1 .. 512) := [others => 0];
      Msg   : aliased Log_Pb.LogEntry;
      Stream : aliased Nanopb.OStream;
      Got, C_Len : Nanopb.Size_T;
      Name : constant Interfaces.C.char_array := Interfaces.C.To_C ("cross");
   begin
      Nanopb.Memset
        (Msg'Address, 0,
         Nanopb.Size_T (Log_Pb.LogEntry'Object_Size / System.Storage_Unit));
      Msg.event.occurred := (seconds => 1_700_000_000, nanos => 125_000_000);
      Msg.event.has_revised := Nanopb.To_Bool (True);
      Msg.event.revised := (seconds => 1_700_000_001, nanos => 1);
      Msg.event.hops_count := 2;
      Msg.event.hops (0) := (seconds => 1_700_000_002, nanos => 2);
      Msg.event.hops (1) := (seconds => 1_700_000_003, nanos => 3);
      Msg.event.which_when := 4;
      Msg.event.when_Id.scheduled := (seconds => 1_700_000_004, nanos => 4);
      Msg.has_note := Nanopb.To_Bool (True);
      Msg.note (0 .. Name'Length - 1) := Name;

      Stream := Nanopb.Pb_Ostream_From_Buffer
        (Buf (Buf'First)'Address, Nanopb.Size_T (Buf'Length));
      if not Nanopb.Is_True (Nanopb.Pb_Encode
        (Stream'Access, Log_Pb.LogEntry_Msg'Access, Msg'Address))
      then
         Fail ("log ada encode");
         return;
      end if;
      Got := Stream.Bytes_Written;
      C_Len := C_Encode_Log (C_Buf (C_Buf'First)'Address, Nanopb.Size_T (C_Buf'Length));
      if C_Len = 0 or else C_Len /= Got then
         Fail ("log length ada" & Got'Image & " c" & C_Len'Image);
         return;
      end if;
      for I in 1 .. Stream_Element_Offset (C_Len) loop
         if Buf (I) /= C_Buf (I) then
            Fail ("log byte" & I'Image & " differs from C");
            return;
         end if;
      end loop;
      if C_Check_Log (Buf (Buf'First)'Address, Got) /= 0 then
         Fail ("log C rejected Ada bytes");
      end if;

      declare
         Decoded : aliased Log_Pb.LogEntry;
         Input : aliased Nanopb.IStream :=
           Nanopb.Pb_Istream_From_Buffer (C_Buf (C_Buf'First)'Address, C_Len);
      begin
         if not Nanopb.Is_True (Nanopb.Pb_Decode
           (Input'Access, Log_Pb.LogEntry_Msg'Access, Decoded'Address))
           or else Decoded.event.occurred.seconds /= 1_700_000_000
           or else Decoded.event.occurred.nanos /= 125_000_000
           or else not Nanopb.Is_True (Decoded.event.has_revised)
           or else Decoded.event.revised.nanos /= 1
           or else Decoded.event.hops_count /= 2
           or else Decoded.event.hops (1).nanos /= 3
           or else Decoded.event.which_when /= 4
           or else Decoded.event.when_Id.scheduled.seconds /= 1_700_000_004
           or else not Nanopb.Is_True (Decoded.has_note)
         then
            Fail ("log Ada decode of C bytes");
         else
            Put_Line ("timestamp log wire" & Got'Image & " matches C");
         end if;
      end;
   end Timestamp_Round_Trip;

   procedure Note_Round_Trip is
      Buf : Stream_Element_Array (1 .. 16) := [others => 0];
      Len : constant Nanopb.Size_T :=
        Note_Support.Encode (Buf (Buf'First)'Address, Nanopb.Size_T (Buf'Length));
   begin
      if Len /= 4
        or else Buf (1) /= Stream_Element'Val (16#0A#)
        or else Buf (2) /= Stream_Element'Val (2)
        or else Buf (3) /= Stream_Element'Val (Character'Pos ('h'))
        or else Buf (4) /= Stream_Element'Val (Character'Pos ('i'))
        or else not Note_Support.Decode (Buf (Buf'First)'Address, Len)
      then
         Fail ("note callback round-trip");
      else
         Put_Line ("note callback round-trip ok");
      end if;
   end Note_Round_Trip;

begin
   Report_Sizes;
   Round_Trip (Ticks => False);
   Round_Trip (Ticks => True);
   Note_Round_Trip;
   Timestamp_Round_Trip;
   if Failures = 0 then
      Put_Line ("ALL CHECKS PASSED");
   else
      Put_Line ("FAILED:" & Failures'Image);
      Ada.Command_Line.Set_Exit_Status (Ada.Command_Line.Failure);
   end if;
end Host_Roundtrip;
