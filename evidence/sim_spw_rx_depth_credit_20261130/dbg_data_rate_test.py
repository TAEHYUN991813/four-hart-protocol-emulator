

@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_dbg_data_rate(dut):
    """debug (B6 judgement): echo time of 400 data characters at 10 Mbit/s (credit window effect)."""
    b = Bench(dut)
    await b.start()
    await chip_reset(b)
    node = NodePB(b, auto_start=True)
    await boot_node_pb(b, mode=1)
    await wait_both_run(b, node)
    st_ = {"stall_us": 0}

    async def stall():
        while True:
            await Timer(1, unit="us")
            if node.tx_queue and node.tx_credit <= 0 and node.state == "Run":
                st_["stall_us"] += 1
    s = cocotb.start_soon(stall())
    pk = [(bytes((7 * i + k) & 0xFF for i in range(100)), EOP) for k in range(4)]
    t0 = get_sim_time("us")
    await echo_packets(b, node, pk, 5000)
    t1 = get_sim_time("us")
    s.cancel()
    stt = await chip_state(b)
    dut._log.info(f"DBG data rate: 400 data characters echoed in {round(t1 - t0, 1)} us "
                  f"({round(404 * 10 / (t1 - t0), 2)} Mbit/s of N-Chars), node waited on credit {st_['stall_us']} us, chip {stt}")
    node.stop()
