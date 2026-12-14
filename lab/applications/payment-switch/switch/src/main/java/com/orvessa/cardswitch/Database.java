package com.orvessa.cardswitch;

import com.zaxxer.hikari.HikariConfig;
import com.zaxxer.hikari.HikariDataSource;
import org.jpos.q2.QBeanSupport;
import org.jpos.util.NameRegistrar;

import javax.sql.DataSource;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;
import java.sql.Connection;
import java.sql.SQLException;
import java.sql.Statement;

public class Database extends QBeanSupport {
    private static final String NAME = "switch-database";
    private HikariDataSource dataSource;

    @Override
    protected void startService() throws Exception {
        HikariConfig config = new HikariConfig();
        config.setPoolName("switch");
        config.setJdbcUrl(cfg.get("url"));
        config.setUsername(cfg.get("user"));
        config.setPassword(cfg.get("password"));
        config.setMaximumPoolSize(cfg.getInt("pool-size", 12));
        config.setInitializationFailTimeout(-1);
        dataSource = new HikariDataSource(config);
        migrate(cfg.getInt("connect-attempts", 60));
        NameRegistrar.register(NAME, this);
        getLog().info("database ready");
    }

    @Override
    protected void stopService() {
        NameRegistrar.unregister(NAME);
        if (dataSource != null) {
            dataSource.close();
        }
    }

    private void migrate(int attempts) throws Exception {
        String schema;
        try (InputStream in = Database.class.getResourceAsStream("/schema.sql")) {
            schema = new String(in.readAllBytes(), StandardCharsets.UTF_8);
        }
        SQLException last = null;
        for (int i = 0; i < attempts; i++) {
            try (Connection conn = dataSource.getConnection(); Statement st = conn.createStatement()) {
                st.execute(schema);
                return;
            } catch (SQLException e) {
                last = e;
                Thread.sleep(2000);
            }
        }
        throw last;
    }

    static DataSource get() {
        Database db = NameRegistrar.getIfExists(NAME);
        if (db == null) {
            throw new IllegalStateException("database not started");
        }
        return db.dataSource;
    }
}
