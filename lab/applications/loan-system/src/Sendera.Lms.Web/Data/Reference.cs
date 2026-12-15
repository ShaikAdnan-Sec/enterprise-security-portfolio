namespace Sendera.Lms.Web.Data;

public static class Reference
{
    public static readonly IReadOnlyDictionary<string, string[]> Towns = new Dictionary<string, string[]>
    {
        ["KCH-HQ"] = ["Kuching", "Kota Samarahan", "Bau", "Lundu", "Serian", "Siburan"],
        ["SBW-BR"] = ["Sibu", "Sarikei", "Kanowit", "Kapit", "Selangau", "Bintangor"],
        ["MYY-BR"] = ["Miri", "Marudi", "Limbang", "Lawas", "Bekenu", "Niah"],
        ["BTU-BR"] = ["Bintulu", "Tatau", "Sebauh", "Samalaju"],
        ["SAM-BR"] = ["Sri Aman", "Betong", "Lubok Antu", "Saratok", "Engkilili", "Pusa"],
    };

    public static readonly IReadOnlyList<string> Banks =
    [
        "Maybank", "CIMB Bank", "Public Bank", "RHB Bank", "Hong Leong Bank", "AmBank", "Bank Islam", "Bank Rakyat", "BSN", "Agrobank",
    ];

    public static readonly IReadOnlyList<string> BusinessTypes =
    [
        "Pepper farming", "Oil palm smallholding", "Rubber tapping", "Fruit orchard", "Freshwater fish farming", "Sago processing",
        "Food stall", "Catering", "Sundry shop", "Tailoring", "Handicraft and weaving", "Motorcycle workshop", "Homestay",
        "Boat transport", "Hair salon", "Mobile phone repair", "Bakery", "Poultry rearing",
    ];

    public static readonly IReadOnlyList<string> Channels = ["Cash", "DuitNow", "FPX", "IBG", "Cheque"];

    public static readonly IReadOnlyList<string> ActionTypes = ["Call", "SMS", "Visit", "Letter", "PromiseToPay", "Note"];
}
