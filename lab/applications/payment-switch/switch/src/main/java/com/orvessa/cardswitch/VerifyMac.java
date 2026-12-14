package com.orvessa.cardswitch;

import org.jpos.core.Configurable;
import org.jpos.core.Configuration;
import org.jpos.iso.ISOException;
import org.jpos.iso.ISOMsg;
import org.jpos.iso.ISOUtil;
import org.jpos.transaction.Context;
import org.jpos.transaction.TransactionParticipant;

import java.io.IOException;
import java.io.Serializable;

public class VerifyMac implements TransactionParticipant, Configurable {
    private boolean required;

    @Override
    public void setConfiguration(Configuration cfg) {
        required = cfg.getBoolean("require-mac", true);
    }

    @Override
    public int prepare(long id, Serializable context) {
        Context ctx = (Context) context;
        ISOMsg req = ctx.get(Keys.REQUEST);
        Terminal terminal = ctx.get(Keys.TERMINAL);
        int field = Messages.macField(req);
        ctx.put(Keys.MAC_VERIFIED, false);
        if (!req.hasField(field)) {
            if (required) {
                return Responses.decline(ctx, "63", "message has no MAC");
            }
            ctx.log("message from terminal " + terminal.terminalId() + " has no MAC; accepted because require-mac is false");
            return PREPARED | NO_JOIN | READONLY;
        }
        try {
            byte[] data = Messages.macInput(req);
            String reply = HsmClient.get().command("M8" + terminal.tak() + String.format("%04X", data.length)
                + ISOUtil.hexString(data) + ISOUtil.hexString(req.getBytes(field)));
            if (reply.startsWith("M900")) {
                ctx.put(Keys.MAC_VERIFIED, true);
                return PREPARED | NO_JOIN | READONLY;
            }
            if (reply.startsWith("M901")) {
                return Responses.decline(ctx, "63", "MAC verification failed");
            }
            return Responses.decline(ctx, "96", "HSM error " + reply);
        } catch (ISOException | IOException e) {
            ctx.log(e);
            return Responses.decline(ctx, "96", "MAC verification unavailable");
        }
    }
}
