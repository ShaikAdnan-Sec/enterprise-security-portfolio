package com.orvessa.cardswitch;

import org.jpos.iso.ISOMsg;
import org.jpos.transaction.Context;
import org.jpos.transaction.TransactionParticipant;

import java.io.Serializable;
import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.SQLException;

public class FindOriginal implements TransactionParticipant {
    private static final String SQL = """
        SELECT id, rrn, amount_sen, response_code, stand_in, reversed_at IS NOT NULL AS reversed
          FROM tranlog
         WHERE mti = '0200' AND terminal_id = ? AND stan = ? AND transmitted = ?
         ORDER BY id DESC
         LIMIT 1""";

    @Override
    public int prepare(long id, Serializable context) {
        Context ctx = (Context) context;
        ISOMsg req = ctx.get(Keys.REQUEST);
        String original = req.getString(90);
        if (original == null || original.length() < 20 || !original.startsWith("0200")) {
            return Responses.decline(ctx, "30", "original data elements missing");
        }
        String stan = original.substring(4, 10);
        String transmitted = original.substring(10, 20);
        try (Connection conn = Database.get().getConnection();
             PreparedStatement st = conn.prepareStatement(SQL)) {
            st.setString(1, req.getString(41));
            st.setString(2, stan);
            st.setString(3, transmitted);
            try (ResultSet rs = st.executeQuery()) {
                if (!rs.next()) {
                    return Responses.decline(ctx, "25", "original transaction not found");
                }
                Original o = new Original(rs.getLong("id"), stan, transmitted, rs.getString("rrn"),
                    rs.getLong("amount_sen"), rs.getString("response_code"), rs.getBoolean("stand_in"),
                    rs.getBoolean("reversed"));
                ctx.put(Keys.ORIGINAL, o);
                if (!"00".equals(o.responseCode()) || o.standIn() || o.reversed()) {
                    ctx.put(Keys.SKIP_NETWORK, true);
                }
                return PREPARED | NO_JOIN | READONLY;
            }
        } catch (SQLException e) {
            ctx.log(e);
            return Responses.decline(ctx, "96", "original lookup failed");
        }
    }
}
