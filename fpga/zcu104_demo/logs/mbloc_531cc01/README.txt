bit 02_FPGA_BUILD/zcu104_demo_mbloc_531cc01/zcu104_demo.bit md5 32814bfda1f2bbd13009eb675eceb205
chip src: 07_WT/int6_mbloc 531cc01 (git archive src), FPGA SRAM models: this tree fpga/common (BIST ports), build: this tree fpga/zcu104_demo/scripts/build.tcl
      6.764        0.000                      0                25708        0.015        0.000                      0                25692        0.500        0.000                       0                  7361  
MBIST lines diff against logs/full5a/mbist.txt (old shared-bus controller, F5a src): none
CAN 250 kbit/s with KD240 (SocketCAN): chip->KD240 50/50 frames content-exact (std/ext alternating), KD240->chip 20/20 content-exact, TEC 0 REC 0 bus-off 0 OVR 0
Ethernet 10BASE-T TX to the PC (eno1): 50/50 frames byte-exact against pe_demo.udp_broadcast, IP checksums valid, sequence complete (host/eth_judge.py; control: one flipped byte in logs/eth_tx_50.pcap gives FAIL at frame 7)
S/PDIF 48/44.1/32 kHz and I2S 48/44.1/32 kHz (spdif/, i2s/): every decoded word in the written loop order, S/PDIF low 8 bits zero, I2S WS falls within the documented 2 clocks peak to peak of the nominal grid (host/audio_judge.py; controls: one changed written sample gives FAIL, a +500 ppm grid gives 7.39 clocks FAIL)
