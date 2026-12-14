package com.orvessa.cardswitch;

import org.jpos.iso.ISOException;
import org.jpos.iso.ISOMsg;

import java.util.Arrays;

final class Messages {
    private Messages() {
    }

    static int macField(ISOMsg m) {
        for (int i = 65; i < 128; i++) {
            if (m.hasField(i)) {
                return 128;
            }
        }
        return 64;
    }

    static byte[] macInput(ISOMsg m) throws ISOException {
        ISOMsg unsigned = (ISOMsg) m.clone();
        unsigned.setPackager(m.getPackager());
        unsigned.set(macField(m), new byte[8]);
        byte[] packed = unsigned.pack();
        return Arrays.copyOf(packed, packed.length - 16);
    }
}
