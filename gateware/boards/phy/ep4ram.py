#
# Block RAM helpers for the Cyclone IV
#
# SPDX-License-Identifier: BSD-2-Clause

from migen import *
from migen.fhdl.specials import Memory
from migen.fhdl.decorators import ModuleTransformer

class AlteraByteWriteDualPort(ModuleTransformer):
    """Use altsyncram for memories with a byte-writable port and a read port.

    Quartus uses up to four times as many M9Ks if it has to infer these
    memories from the Verilog that LiteX generates."""

    def transform_fragment(self, i, f):
        found = False
        for mem in sorted(f.specials, key=lambda x: x.duid):
            if not isinstance(mem, Memory) or len(mem.ports) != 2:
                continue
            rw = [p for p in mem.ports if p.we is not None and p.we_granularity == 8]
            ro = [p for p in mem.ports if p.we is None]
            if len(rw) != 1 or len(ro) != 1:
                continue
            found = True
            f.specials -= {mem, *mem.ports}
            f.specials.add(self._altsyncram(mem, rw[0], ro[0]))
        if not found:
            raise ValueError("No byte-writable dual port memory found")

    def _altsyncram(self, mem, a, b):
        assert mem.init is None and a.re is None
        assert not a.async_read and not b.async_read
        assert a.clock.cd == b.clock.cd
        ports = {}
        for n, p in (("a", a), ("b", b)):
            ports.update({
                f"p_width_{n}"        : mem.width,
                f"p_widthad_{n}"      : len(p.adr),
                f"p_numwords_{n}"     : mem.depth,
                f"p_outdata_reg_{n}"  : "UNREGISTERED",
                f"i_address_{n}"      : p.adr,
                f"o_q_{n}"            : p.dat_r,
                f"i_rden_{n}"         : 1 if p.re is None else p.re,
            })
        return Instance("altsyncram", name=mem.name_override,
            p_operation_mode                     = "BIDIR_DUAL_PORT",
            p_intended_device_family             = "Cyclone IV E",
            p_lpm_type                           = "altsyncram",
            p_ram_block_type                     = "M9K",
            p_byte_size                          = 8,
            p_width_byteena_a                    = len(a.we),
            p_width_byteena_b                    = 1,
            p_address_reg_b                      = "CLOCK0",
            p_indata_reg_b                       = "CLOCK0",
            p_wrcontrol_wraddress_reg_b          = "CLOCK0",
            p_rdcontrol_reg_b                    = "CLOCK0",
            p_power_up_uninitialized             = "FALSE",
            p_read_during_write_mode_mixed_ports = "OLD_DATA",
            p_read_during_write_mode_port_a      = "NEW_DATA_WITH_NBE_READ",
            i_clock0    = a.clock,
            i_wren_a    = a.we != 0,
            i_byteena_a = a.we,
            i_data_a    = a.dat_w,
            i_wren_b    = 0,
            i_data_b    = Constant(0, mem.width),
            **ports)
