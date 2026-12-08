#include <string.h>
#include <stdint.h>
#include "pb_encode.h"
#include "pb_decode.h"
#include "sample.pb.h"

static void fill(Sample *msg, int ticks)
{
    memset(msg, 0, sizeof(*msg));
    msg->id = 42;
    msg->has_name = true;
    memcpy(msg->name, "probe", 6);
    msg->has_active = true;
    msg->active = true;
    msg->samples_count = 3;
    msg->samples[0] = 10;
    msg->samples[1] = -2;
    msg->samples[2] = 7;
    msg->payload.size = 4;
    msg->payload.bytes[0] = 1;
    msg->payload.bytes[1] = 2;
    msg->payload.bytes[2] = 3;
    msg->payload.bytes[3] = 4;
    msg->mac[0] = 0xAA; msg->mac[1] = 0xBB; msg->mac[2] = 0xCC;
    msg->mac[3] = 0xDD; msg->mac[4] = 0xEE; msg->mac[5] = 0xFF;
    msg->has_temperature = true;
    msg->temperature = 21.5;
    msg->unit = Unit_UNIT_CELSIUS;
    msg->flags[0] = 9;
    msg->flags[1] = 8;
    msg->flags[2] = 7;
    msg->origin.x = 100;
    msg->origin.y = -5;
    msg->has_gain = true;
    msg->gain = 12;
    if (ticks) {
        msg->which_reading = 10;
        msg->reading.ticks = 99;
    } else {
        msg->which_reading = 9;
        msg->reading.volts = 3.25f;
    }
}

size_t c_encode_sample(uint8_t *buf, size_t cap, int ticks)
{
    Sample msg;
    pb_ostream_t stream = pb_ostream_from_buffer(buf, cap);
    fill(&msg, ticks);
    if (!pb_encode(&stream, Sample_fields, &msg))
        return 0;
    return stream.bytes_written;
}

int c_check_sample(const uint8_t *buf, size_t len, int ticks)
{
    Sample msg;
    pb_istream_t stream = pb_istream_from_buffer(buf, len);
    if (!pb_decode(&stream, Sample_fields, &msg))
        return 1;
    if (msg.id != 42 || !msg.has_name || strcmp(msg.name, "probe") != 0)
        return 2;
    if (!msg.has_active || !msg.active || msg.samples_count != 3)
        return 3;
    if (msg.samples[0] != 10 || msg.samples[1] != -2 || msg.samples[2] != 7)
        return 4;
    if (msg.payload.size != 4 || msg.payload.bytes[0] != 1 || msg.payload.bytes[3] != 4)
        return 5;
    if (msg.mac[0] != 0xAA || msg.mac[5] != 0xFF)
        return 6;
    if (!msg.has_temperature || msg.temperature != 21.5)
        return 7;
    if (msg.unit != Unit_UNIT_CELSIUS)
        return 8;
    if (msg.flags[0] != 9 || msg.flags[1] != 8 || msg.flags[2] != 7)
        return 9;
    if (msg.origin.x != 100 || msg.origin.y != -5 || !msg.has_gain || msg.gain != 12)
        return 10;
    if (!ticks) {
        if (msg.which_reading != 9 || msg.reading.volts != 3.25f)
            return 11;
    } else if (msg.which_reading != 10 || msg.reading.ticks != 99) {
        return 12;
    }
    return 0;
}
