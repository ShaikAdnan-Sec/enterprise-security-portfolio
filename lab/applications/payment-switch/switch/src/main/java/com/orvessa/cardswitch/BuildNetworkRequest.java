package com.orvessa.cardswitch;

import org.jpos.core.Configurable;
import org.jpos.core.Configuration;
import org.jpos.iso.ISOException;
import org.jpos.iso.ISOMsg;
import org.jpos.iso.ISOUtil;
import org.jpos.transaction.Context;
import org.jpos.transaction.TransactionParticipant;

import java.io.Serializable;
import java.time.ZoneOffset;
import java.time.ZonedDateTime;
import java.time.format.DateTimeFormatter;

public class BuildNetworkRequest implements TransactionParticipant, Configurable {
    private static final int[] PURCHASE_FIELDS = {2, 3, 4, 7, 11, 12, 13, 14, 22, 25, 35, 41, 42, 49};
    private static final int[] REVERSAL_FIELDS = {2, 3, 4, 11, 12, 13, 22, 25, 41, 42, 49};
    private static final DateTimeFormatter TRANSMISSION = DateTimeFormatter.ofPattern("MMddHHmmss");
    private String acquirer;
    private String country;

    @Override
    public void setConfiguration(Configuration cfg) {
        acquirer = cfg.get("acquirer-id", "458001");
        country = cfg.get("country", "MY");
    }

    @Override
    public int prepare(long id, Serializable context) {
        Context ctx = (Context) context;
        if (Boolean.TRUE.equals(ctx.get(Keys.SKIP_NETWORK))) {
            return PREPARED | NO_JOIN | READONLY;
        }
        ISOMsg req = ctx.get(Keys.REQUEST);
        ISOMsg resp = ctx.get(Keys.RESPONSE);
        Terminal terminal = ctx.get(Keys.TERMINAL);
        try {
            ISOMsg out;
            if ("0200".equals(req.getMTI())) {
                out = (ISOMsg) req.clone(PURCHASE_FIELDS);
                out.setMTI("0200");
                out.set(18, terminal.mcc());
                out.set(43, cardAcceptor(terminal));
                String pinBlock = ctx.getString(Keys.NETWORK_PIN_BLOCK);
                if (pinBlock != null) {
                    out.set(52, ISOUtil.hex2byte(pinBlock));
                }
                out.set(37, resp.getString(37));
            } else {
                Original original = ctx.get(Keys.ORIGINAL);
                out = (ISOMsg) req.clone(REVERSAL_FIELDS);
                out.setMTI(req.getMTI());
                out.set(7, ZonedDateTime.now(ZoneOffset.UTC).format(TRANSMISSION));
                out.set(37, original.rrn());
                out.set(90, "0200" + original.stan() + original.transmitted() + ISOUtil.zeropad(acquirer, 11) + "00000000000");
            }
            out.set(32, acquirer);
            ctx.put(Keys.NETWORK_REQUEST, out);
            return PREPARED | NO_JOIN | READONLY;
        } catch (ISOException e) {
            ctx.log(e);
            return Responses.decline(ctx, "96", "could not build the network request");
        }
    }

    private String cardAcceptor(Terminal terminal) {
        String name = ISOUtil.strpad(terminal.merchantName(), 25).substring(0, 25);
        String city = ISOUtil.strpad(terminal.city(), 13).substring(0, 13);
        return name + city + country;
    }
}
