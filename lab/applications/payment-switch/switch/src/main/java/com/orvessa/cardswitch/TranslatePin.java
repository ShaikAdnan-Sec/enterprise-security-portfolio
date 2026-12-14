package com.orvessa.cardswitch;

import org.jpos.iso.ISOMsg;
import org.jpos.iso.ISOUtil;
import org.jpos.transaction.Context;
import org.jpos.transaction.TransactionParticipant;

import java.io.IOException;
import java.io.Serializable;
import java.sql.Connection;
import java.sql.ResultSet;
import java.sql.SQLException;
import java.sql.Statement;

public class TranslatePin implements TransactionParticipant {
    @Override
    public int prepare(long id, Serializable context) {
        Context ctx = (Context) context;
        ISOMsg req = ctx.get(Keys.REQUEST);
        if (!req.hasField(52)) {
            return PREPARED | NO_JOIN | READONLY;
        }
        Terminal terminal = ctx.get(Keys.TERMINAL);
        try {
            String zpk = zoneKey();
            String reply = HsmClient.get().command("CA" + terminal.tpk() + zpk + "12"
                + ISOUtil.hexString(req.getBytes(52)) + "0101" + Pan.account(req.getString(2)));
            if (reply.startsWith("CB00")) {
                ctx.put(Keys.NETWORK_PIN_BLOCK, reply.substring(6, 22));
                return PREPARED | NO_JOIN | READONLY;
            }
            if (reply.startsWith("CB20") || reply.startsWith("CB24")) {
                return Responses.decline(ctx, "55", "PIN block could not be decrypted");
            }
            return Responses.decline(ctx, "96", "HSM error " + reply);
        } catch (IOException | SQLException e) {
            ctx.log(e);
            return Responses.decline(ctx, "96", "PIN translation unavailable");
        }
    }

    private static String zoneKey() throws SQLException {
        try (Connection conn = Database.get().getConnection();
             Statement st = conn.createStatement();
             ResultSet rs = st.executeQuery("SELECT cryptogram FROM zone_keys WHERE name = 'ZPK'")) {
            if (!rs.next()) {
                throw new SQLException("zone PIN key not loaded");
            }
            return rs.getString(1);
        }
    }
}
