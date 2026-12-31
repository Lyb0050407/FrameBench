# Statistics core

The caller owns both buffers. Pass a writable array of positive latency values in milliseconds and a separate array of five doubles. The input is sorted in place. The output order is mean, P50, P95, P99 and maximum. See stats.c for return codes.
