package com.orvessa.cardswitch;

import org.jpos.iso.ISOMsg;
import org.jpos.iso.ISOUtil;
import org.jpos.iso.packager.GenericPackager;
import org.junit.jupiter.api.Test;

import java.nio.charset.StandardCharsets;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertTrue;

class SwitchRulesTest {
    private static final String PURCHASE_MAC_INPUT = "0200723C048020C0900116476173001234567100000000000001234512131010100001231810101213291205100294761730012345671=29122010000070000001OFGMY00001000004580123456789ABCDEF";
    private static final String REVERSAL_MAC_INPUT = "0400F220000000C080000000004000000001164761730012345671000000000000012345121310111100012470000001OFGMY0000100000458020000012312131010100000000000000000000000";

    @Test
    void standInWithZeroLimitApprovesAnyAmount() {
        assertTrue(StandIn.approves(0, 5_000_000));
        assertTrue(StandIn.approves(20_000, 20_000));
        assertFalse(StandIn.approves(20_000, 20_001));
    }

    @Test
    void panHelpersKeepOnlyTheTruncatedFormAndAToken() {
        String pan = "4761730012345671";
        assertEquals("476173", Pan.first6(pan));
        assertEquals("5671", Pan.last4(pan));
        assertEquals("173001234567", Pan.account(pan));
        assertNull(Pan.first6("1234"));
        byte[] key = new byte[32];
        assertEquals(64, Pan.token(key, pan).length());
        assertFalse(Pan.token(key, pan).contains("5671"));
    }

    @Test
    void retrievalReferenceIsTwelveDigits() {
        String rrn = PrepareTransaction.retrievalReference("123");
        assertEquals(12, rrn.length());
        assertTrue(rrn.endsWith("000123"));
    }

    @Test
    void macInputMatchesWhatTheTerminalsSign() throws Exception {
        GenericPackager packager = new GenericPackager("jar:packager/iso87ascii.xml");
        ISOMsg purchase = new ISOMsg("0200");
        purchase.setPackager(packager);
        purchase.set(2, "4761730012345671");
        purchase.set(3, "000000");
        purchase.set(4, "000000012345");
        purchase.set(7, "1213101010");
        purchase.set(11, "000123");
        purchase.set(12, "181010");
        purchase.set(13, "1213");
        purchase.set(14, "2912");
        purchase.set(22, "051");
        purchase.set(25, "00");
        purchase.set(35, "4761730012345671=291220100000");
        purchase.set(41, "70000001");
        purchase.set(42, "OFGMY0000100000");
        purchase.set(49, "458");
        purchase.set(52, ISOUtil.hex2byte("0123456789ABCDEF"));
        assertEquals(PURCHASE_MAC_INPUT, macInput(purchase));

        ISOMsg reversal = new ISOMsg("0400");
        reversal.setPackager(packager);
        reversal.set(2, "4761730012345671");
        reversal.set(3, "000000");
        reversal.set(4, "000000012345");
        reversal.set(7, "1213101111");
        reversal.set(11, "000124");
        reversal.set(41, "70000001");
        reversal.set(42, "OFGMY0000100000");
        reversal.set(49, "458");
        reversal.set(90, "020000012312131010100000000000000000000000");
        assertEquals(128, Messages.macField(reversal));
        assertEquals(REVERSAL_MAC_INPUT, macInput(reversal));
    }

    private static String macInput(ISOMsg m) throws Exception {
        return new String(Messages.macInput(m), StandardCharsets.US_ASCII);
    }
}
