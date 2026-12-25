

@cocotb.test(timeout_time=400, timeout_unit="ms")
@no_late_at_end
async def test_dbg_dcc_flow(dut):
    """debug (B6 judgement): D C C rounds from a credit-keeping node; occupancy, first overflow."""
    b = Bench(dut)
    await b.start()
    su = dut.user_project.u_su
    rounds = int(os.environ.get("DCC_ROUNDS", "8"))
    st_ = {"max": 0, "over_t": None, "sent_at_over": None, "stall_us": 0}
    await chip_reset(b)
    node = NodePB(b, auto_start=True)
    await boot_node_pb(b, mode=1)
    await wait_both_run(b, node)

    def sent():
        return sum(1 for x in node.sym_log if isinstance(x, tuple) and x[0] in ("data", "ctrl"))
    s0 = sent()

    sh = {"q": None, "bad": [], "full_pp": 0, "wraps": 0, "lastw": 0}

    async def mon():
        while True:
            await RisingEdge(dut.clk)
            await ReadOnly()
            # shadow FIFO: the inputs of the clock that just ended were sampled before it
            q = int(su.rqc.value)
            hd = int(su.rhead.value)
            rh = int(su.rr_h.value)
            if st_["over_t"] is not None:
                continue
            if sh["q"] is None:
                if q == 0:
                    sh["q"] = []
                continue
            if len(sh["q"]) != q:
                sh["bad"].append(("count", get_sim_time("ns"), len(sh["q"]), q))
            elif q and (sh["q"][0][0] & 0xFF) != hd:
                sh["bad"].append(("head", get_sim_time("ns"), sh["q"][0], hd))
            elif q and sh["q"][0][1] != rh:
                sh["bad"].append(("repeats", get_sim_time("ns"), sh["q"][0], rh))
            w = int(su.rwp.value)
            if w < sh["lastw"]:
                sh["wraps"] += 1
            sh["lastw"] = w
            push, merge = int(su.rpush_ok.value), int(su.rmerge.value)
            pop, pope = int(su.rpop.value), int(su.rpop_e.value)
            d = (int(su.rp_h.value) << 8) | int(su.rp_d.value)
            Q = sh["q"]
            if int(su.rflush.value) or int(su.clear.value):
                Q.clear()
                continue
            if push and pope and q == len(Q) and int(su.rfull.value):
                sh["full_pp"] += 1
            one = len(Q) == 1
            if merge and not (pop and not pope and one):
                Q[-1][1] += 1
            if pop and not pope and not (merge and one):
                Q[0][1] -= 1
            if pope:
                Q.pop(0)
            if push:
                Q.append([d, 0])
            if q > st_["max"]:
                st_["max"] = q
            if int(su.over.value) and st_["over_t"] is None:
                st_["over_t"] = get_sim_time("us")
                st_["sent_at_over"] = sent() - s0

    async def stall():
        while True:
            await Timer(1, unit="us")
            if node.tx_queue and node.tx_credit <= 0 and node.state == "Run":
                st_["stall_us"] += 1
    m = cocotb.start_soon(mon())
    s = cocotb.start_soon(stall())
    pk = [p for k in range(rounds) for p in ((bytes([5]), EOP), (b"", EEP))]
    t0 = get_sim_time("us")
    for p_, e_ in pk:
        node.send_packet(p_, e_)
    while len(node.packets()) < len(pk) and get_sim_time("us") - t0 < 40 * rounds + 500 and st_["over_t"] is None:
        await Timer(10, unit="us")
    t1 = get_sim_time("us")
    m.cancel()
    s.cancel()
    stt = await chip_state(b)
    ov = st_["over_t"]
    so = st_["sent_at_over"]
    dut._log.info(f"DBG dcc flow: rounds {rounds}, packets back {len(node.packets())} of {len(pk)}, "
                  f"FIFO max {st_['max']}, first overflow {None if ov is None else round(ov - t0, 2)} us after the first send, "
                  f"N-Chars sent by then {so} (round {None if so is None else so // 3 + 1}), "
                  f"node waited on credit {st_['stall_us']} us, time {round(t1 - t0, 1)} us, chip {stt}; shadow FIFO "
                  f"mismatches {len(sh['bad'])} {sh['bad'][:3]}, pushes with a pop at full {sh['full_pp']}, write pointer wraps {sh['wraps']}")
    node.stop()
