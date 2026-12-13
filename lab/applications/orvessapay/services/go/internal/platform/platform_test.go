package platform

import "testing"

func TestParseAmount(t *testing.T) {
	valid := map[string]int64{"1": 100, "1.5": 150, "12.34": 1234, "0.01": 1, "1000000000.00": 100000000000}
	for input, want := range valid {
		got, err := ParseAmount(input)
		if err != nil || got != want {
			t.Errorf("ParseAmount(%q) = %d, %v; want %d", input, got, err, want)
		}
	}
	for _, input := range []string{"", "-1", "+1", "1.", "1.234", "abc", "1e3", "1000000001", "1.2.3"} {
		if _, err := ParseAmount(input); err == nil {
			t.Errorf("ParseAmount(%q) accepted", input)
		}
	}
}

func TestFormatMinor(t *testing.T) {
	for minor, want := range map[int64]string{0: "0.00", 5: "0.05", 1234: "12.34", -250: "-2.50"} {
		if got := FormatMinor(minor); got != want {
			t.Errorf("FormatMinor(%d) = %s; want %s", minor, got, want)
		}
	}
}

func TestParseTokens(t *testing.T) {
	got := ParseTokens("wallet-api=abc, promotions=def,,broken")
	if len(got) != 2 || got["abc"] != "wallet-api" || got["def"] != "promotions" {
		t.Fatalf("got %v", got)
	}
}
