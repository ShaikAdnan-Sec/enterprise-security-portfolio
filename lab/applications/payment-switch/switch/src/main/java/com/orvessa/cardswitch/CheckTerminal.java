package com.orvessa.cardswitch;

import org.jpos.iso.ISOMsg;
import org.jpos.transaction.Context;
import org.jpos.transaction.TransactionParticipant;

import java.io.Serializable;
import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.SQLException;

public class CheckTerminal implements TransactionParticipant {
    private static final String SQL = """
        SELECT t.merchant_id, t.status AS terminal_status, t.tpk, t.tak,
               m.name, m.mcc, m.city, m.status AS merchant_status
          FROM terminals t JOIN merchants m USING (merchant_id)
         WHERE t.terminal_id = ?""";

    @Override
    public int prepare(long id, Serializable context) {
        Context ctx = (Context) context;
        ISOMsg req = ctx.get(Keys.REQUEST);
        String terminalId = req.getString(41);
        String merchantId = req.getString(42);
        if (terminalId == null || merchantId == null) {
            return Responses.decline(ctx, "30", "terminal or merchant identifier missing");
        }
        try (Connection conn = Database.get().getConnection();
             PreparedStatement st = conn.prepareStatement(SQL)) {
            st.setString(1, terminalId);
            try (ResultSet rs = st.executeQuery()) {
                if (!rs.next()) {
                    return Responses.decline(ctx, "03", "unknown terminal " + terminalId);
                }
                if (!"active".equals(rs.getString("terminal_status")) || !"active".equals(rs.getString("merchant_status"))) {
                    return Responses.decline(ctx, "03", "terminal or merchant not active");
                }
                if (!merchantId.equals(rs.getString("merchant_id"))) {
                    return Responses.decline(ctx, "03", "terminal is not registered to merchant " + merchantId);
                }
                ctx.put(Keys.TERMINAL, new Terminal(terminalId, merchantId, rs.getString("name"), rs.getString("mcc"),
                    rs.getString("city"), rs.getString("tpk"), rs.getString("tak")));
                return PREPARED | NO_JOIN | READONLY;
            }
        } catch (SQLException e) {
            ctx.log(e);
            return Responses.decline(ctx, "96", "terminal lookup failed");
        }
    }
}
