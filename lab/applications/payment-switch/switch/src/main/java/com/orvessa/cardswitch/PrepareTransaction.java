package com.orvessa.cardswitch;

import org.jpos.iso.ISOException;
import org.jpos.iso.ISOMsg;
import org.jpos.transaction.Context;
import org.jpos.transaction.TransactionParticipant;

import java.io.Serializable;
import java.time.ZoneId;
import java.time.ZonedDateTime;

public class PrepareTransaction implements TransactionParticipant {
    private static final int[] ECHOED = {0, 3, 4, 7, 11, 12, 13, 41, 42, 49, 70, 90};
    private static final ZoneId MALAYSIA = ZoneId.of("Asia/Kuala_Lumpur");

    @Override
    public int prepare(long id, Serializable context) {
        Context ctx = (Context) context;
        ISOMsg req = ctx.get(Keys.REQUEST);
        ctx.put(Keys.STARTED, System.nanoTime());
        try {
            String mti = req.getMTI();
            ctx.put(Keys.TXNNAME, mti);
            ISOMsg resp = (ISOMsg) req.clone(ECHOED);
            resp.setResponseMTI();
            resp.set(39, "96");
            if (!mti.startsWith("08")) {
                resp.set(37, retrievalReference(req.getString(11)));
            }
            ctx.put(Keys.RESPONSE, resp);
            return PREPARED | NO_JOIN | READONLY;
        } catch (ISOException e) {
            ctx.log(e);
            return ABORTED | NO_JOIN;
        }
    }

    static String retrievalReference(String stan) {
        ZonedDateTime now = ZonedDateTime.now(MALAYSIA);
        String trace = stan == null ? "000000" : String.format("%6s", stan).replace(' ', '0');
        return String.format("%d%03d%02d%s", now.getYear() % 10, now.getDayOfYear(), now.getHour(), trace);
    }
}
