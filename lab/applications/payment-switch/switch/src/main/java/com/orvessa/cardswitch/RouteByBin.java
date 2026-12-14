package com.orvessa.cardswitch;

import org.jpos.iso.ISOMsg;
import org.jpos.transaction.Context;
import org.jpos.transaction.TransactionParticipant;

import java.io.Serializable;
import java.sql.Connection;
import java.sql.PreparedStatement;
import java.sql.ResultSet;
import java.sql.SQLException;

public class RouteByBin implements TransactionParticipant {
    private static final String SQL = """
        SELECT destination FROM bins
         WHERE ? LIKE prefix || '%'
         ORDER BY length(prefix) DESC
         LIMIT 1""";

    @Override
    public int prepare(long id, Serializable context) {
        Context ctx = (Context) context;
        ISOMsg req = ctx.get(Keys.REQUEST);
        String pan = req.getString(2);
        if (pan == null || pan.length() < 13 || !pan.chars().allMatch(Character::isDigit)) {
            return Responses.decline(ctx, "14", "invalid card number");
        }
        try (Connection conn = Database.get().getConnection();
             PreparedStatement st = conn.prepareStatement(SQL)) {
            st.setString(1, pan);
            try (ResultSet rs = st.executeQuery()) {
                if (!rs.next()) {
                    return Responses.decline(ctx, "14", "no route for BIN " + Pan.first6(pan));
                }
                ctx.put(Keys.DESTINATION, rs.getString(1));
                return PREPARED | NO_JOIN | READONLY;
            }
        } catch (SQLException e) {
            ctx.log(e);
            return Responses.decline(ctx, "96", "routing lookup failed");
        }
    }
}
