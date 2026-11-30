using System.Diagnostics;
using System.Text.Json;
using System.Text.Json.Serialization;
using System.Text.RegularExpressions;

var builder = WebApplication.CreateBuilder(new WebApplicationOptions
{
    Args = args,
    ContentRootPath = AppContext.BaseDirectory,
    WebRootPath = Path.Combine(AppContext.BaseDirectory, "wwwroot")
});

builder.Services.AddHttpClient();
builder.Services.AddCors(options =>
{
    options.AddDefaultPolicy(policy =>
    {
        policy.AllowAnyOrigin().AllowAnyHeader().AllowAnyMethod();
    });
});

var app = builder.Build();

app.UseCors();
app.UseDefaultFiles();
app.UseStaticFiles();

// 1. Health check
app.MapGet("/health", () => Results.Ok(new
{
    status = "ok",
    has_env_api_key = !string.IsNullOrWhiteSpace(Environment.GetEnvironmentVariable("GEMINI_API_KEY")),
    model = Environment.GetEnvironmentVariable("GEMINI_MODEL") ?? "gemini-2.5-flash",
    platform = "MonsterASP.NET (.NET 8.0)"
}));

// 2. Deterministic NIC Decoder API
app.MapPost("/api/decode-nic", (NICDecodeRequest request) =>
{
    var result = SriLankanNIC.Decode(request.nic_number);
    return Results.Ok(result);
});

// 3. Automated ID Card Scanner API
app.MapPost("/api/scan-front", async (HttpRequest request, IHttpClientFactory httpClientFactory) =>
{
    var sw = Stopwatch.StartNew();
    var form = await request.ReadFormAsync();
    var imageFile = form.Files.GetFile("image");
    var userApiKey = form["api_key"].ToString();
    var sampleId = form["sample_id"].ToString();

    var effectiveApiKey = !string.IsNullOrWhiteSpace(userApiKey)
        ? userApiKey.Trim()
        : Environment.GetEnvironmentVariable("GEMINI_API_KEY")?.Trim();

    // Handle Quick Sample Cards
    if (!string.IsNullOrWhiteSpace(sampleId))
    {
        var sample = GetSampleResponse(sampleId);
        if (sample != null)
        {
            sample.processing_time_ms = (int)sw.ElapsedMilliseconds;
            return Results.Ok(sample);
        }
    }

    if (imageFile == null || imageFile.Length == 0)
    {
        return Results.BadRequest(new { detail = "No image file uploaded." });
    }

    using var memoryStream = new MemoryStream();
    await imageFile.CopyToAsync(memoryStream);
    var imageBytes = memoryStream.ToArray();

    // If an API key is available (either entered in UI settings or via environment variable)
    if (!string.IsNullOrWhiteSpace(effectiveApiKey))
    {
        try
        {
            var client = httpClientFactory.CreateClient();
            var mimeType = string.IsNullOrWhiteSpace(imageFile.ContentType) ? "image/jpeg" : imageFile.ContentType;
            var scan = await CallGeminiVisionAsync(client, imageBytes, mimeType, effectiveApiKey);
            scan.processing_time_ms = (int)sw.ElapsedMilliseconds;
            return Results.Ok(scan);
        }
        catch (Exception ex)
        {
            return Results.Ok(new FrontScanResponse
            {
                success = false,
                warnings = new List<string> { $"Gemini AI extraction: {ex.Message}. Please verify your API key in AI Settings." },
                processing_time_ms = (int)sw.ElapsedMilliseconds
            });
        }
    }

    // Default response when no Gemini API key is configured
    return Results.Ok(new FrontScanResponse
    {
        success = true,
        document_type = "ID Card Scan",
        card_side = "Front",
        warnings = new List<string> {
            "Tip: Paste your free Gemini API Key in 'AI Settings' at the top right to enable instant AI recognition on MonsterASP.NET."
        },
        processing_time_ms = (int)sw.ElapsedMilliseconds
    });
});

app.MapFallbackToFile("index.html");

app.Run();

// ----------------------------------------------------
// Helper Methods & Gemini Integration
// ----------------------------------------------------
static async Task<FrontScanResponse> CallGeminiVisionAsync(HttpClient client, byte[] imageBytes, string mimeType, string apiKey)
{
    var base64Data = Convert.ToBase64String(imageBytes);
    var url = $"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={apiKey}";

    var prompt = """
    You are an expert Sri Lankan National Identity Card (NIC) scanner and OCR engine.
    Analyze this uploaded image (Front, Backside, or Combined Both Sides of Sri Lankan Smart NIC or Old NIC).
    Extract the following fields accurately and return STRICT JSON with this exact structure:
    {
      "document_type": "Smart NIC" or "Old NIC (Backside)" or "Smart NIC (Backside)",
      "card_side": "Front" or "Back" or "Both",
      "name": "Full Name in English (properly spaced)",
      "name_native": "Full Name in Sinhala or Tamil Unicode (e.g. ජයසිංහ කංකානමලාගේ මනෝජ් සමීර විජේරත්න)",
      "other_names": "",
      "date_of_birth": "YYYY-MM-DD",
      "birth_place": "Birth Place (e.g. පොලොන්නරුව / DIKOYA)",
      "sex": "Male" or "Female",
      "sex_native": "පුරුෂ" or "ස්ත්‍රී",
      "id_card_no": "NIC number or Backside serial code (e.g. 200285701548, 923404783V, E 7712964, F9G06M24 - N)",
      "date_of_issue": "YYYY-MM-DD (if visible on backside)",
      "address": "Address in English (if visible)",
      "address_native": "Address in Sinhala or Tamil (if visible)"
    }
    """;

    var requestBody = new
    {
        contents = new[]
        {
            new
            {
                parts = new object[]
                {
                    new { inline_data = new { mime_type = mimeType, data = base64Data } },
                    new { text = prompt }
                }
            }
        },
        generationConfig = new
        {
            response_mime_type = "application/json"
        }
    };

    var content = new StringContent(JsonSerializer.Serialize(requestBody), System.Text.Encoding.UTF8, "application/json");
    var response = await client.PostAsync(url, content);
    response.EnsureSuccessStatusCode();

    var jsonStr = await response.Content.ReadAsStringAsync();
    using var doc = JsonDocument.Parse(jsonStr);

    var textJson = doc.RootElement
        .GetProperty("candidates")[0]
        .GetProperty("content")
        .GetProperty("parts")[0]
        .GetProperty("text")
        .GetString();

    if (string.IsNullOrWhiteSpace(textJson))
    {
        throw new InvalidOperationException("Gemini returned empty response.");
    }

    var options = new JsonSerializerOptions { PropertyNameCaseInsensitive = true };
    var result = JsonSerializer.Deserialize<FrontScanResponse>(textJson, options) ?? new FrontScanResponse();
    result.success = true;

    // Run NIC validator on extracted ID No
    if (!string.IsNullOrWhiteSpace(result.id_card_no))
    {
        result.nic_decode = SriLankanNIC.Decode(result.id_card_no);
        if (result.nic_decode.is_valid)
        {
            if (string.IsNullOrWhiteSpace(result.date_of_birth) && !string.IsNullOrWhiteSpace(result.nic_decode.derived_dob))
            {
                result.date_of_birth = result.nic_decode.derived_dob;
            }
            if (string.IsNullOrWhiteSpace(result.sex) && !string.IsNullOrWhiteSpace(result.nic_decode.derived_sex))
            {
                result.sex = result.nic_decode.derived_sex;
                result.sex_native = result.sex == "Female" ? "ස්ත්‍රී" : "පුරුෂ";
            }
        }
    }

    return result;
}

static FrontScanResponse? GetSampleResponse(string sampleId)
{
    return sampleId switch
    {
        "smart_nic" => new FrontScanResponse
        {
            success = true,
            document_type = "Smart NIC",
            card_side = "Front",
            name = "ASHOK KUMARAN ANITHA",
            name_native = "අශෝක් කුමාරන් අනිතා",
            date_of_birth = "2002-12-22",
            sex = "Female",
            sex_native = "ස්ත්‍රී",
            id_card_no = "200285701548",
            nic_decode = SriLankanNIC.Decode("200285701548")
        },
        "old_nic_back" => new FrontScanResponse
        {
            success = true,
            document_type = "Old NIC (Backside)",
            card_side = "Back",
            name = "JAYASINGHE KANKANAMLAGE MANOJ SAMEERA WIJERATHNA",
            name_native = "ජයසිංහ කංකානමලාගේ මනෝජ් සමීර විජේරත්න",
            date_of_birth = "1990-01-24",
            sex = "Male",
            sex_native = "පුරුෂ",
            birth_place = "පොලොන්නරුව (Polonnaruwa)",
            address = "JANADARA STORES BARE, 21 KANUWA, JAYANTHIPURA",
            address_native = "ජනාදර ස්ටෝර්ස් බාරේ, 21 කණුව, ජයන්තිපුර.",
            id_card_no = "E 7712964"
        },
        "smart_nic_both" => new FrontScanResponse
        {
            success = true,
            document_type = "Smart NIC (Both Sides)",
            card_side = "Both",
            name = "PATHIRANAGE KAMAL PERERA",
            name_native = "පතිරණගේ කමල් පෙරේරා",
            date_of_birth = "1970-02-11",
            sex = "Male",
            sex_native = "පුරුෂ",
            id_card_no = "197025101155",
            birth_place = "දික්ඔය (DIKOYA)",
            date_of_issue = "2018-07-07",
            address = "400, MATHANORUWA ROAD, RILAVULLA, KANDHANA",
            address_native = "400, මාතනොරුව පාර, රිලවුල්ල, කඳාන.",
            nic_decode = SriLankanNIC.Decode("197025101155")
        },
        "old_nic" => new FrontScanResponse
        {
            success = true,
            document_type = "Old NIC",
            card_side = "Front",
            name = "KANKANAMGE DAYANANDA",
            name_native = "කංකානම්ගේ දයානන්ද",
            date_of_birth = "1964-10-14",
            sex = "Male",
            sex_native = "පුරුෂ",
            id_card_no = "642880193V",
            nic_decode = SriLankanNIC.Decode("642880193V")
        },
        _ => null
    };
}

// ----------------------------------------------------
// Deterministic Sri Lankan NIC Decoder (C# Engine)
// ----------------------------------------------------
public static class SriLankanNIC
{
    private static readonly (int Month, int Days)[] MonthDays = new[]
    {
        (1, 31), (2, 29), (3, 31), (4, 30), (5, 31), (6, 30),
        (7, 31), (8, 31), (9, 30), (10, 31), (11, 30), (12, 31)
    };

    private static readonly Regex OldRegex = new(@"^(\d{2})(\d{3})(\d{4})([VX])$", RegexOptions.IgnoreCase);
    private static readonly Regex NewRegex = new(@"^(\d{4})(\d{3})(\d{5})$");

    public static NICDecodeResult Decode(string? rawNic)
    {
        if (string.IsNullOrWhiteSpace(rawNic))
        {
            return new NICDecodeResult { is_valid = false, notes = new List<string> { "No NIC number provided." } };
        }

        var cleaned = Regex.Replace(rawNic, @"[^0-9A-Za-z]", "").ToUpperInvariant();
        var oldMatch = OldRegex.Match(cleaned);
        var newMatch = NewRegex.Match(cleaned);

        int birthYear, dayCode;
        string nicFormat;
        string? converted12 = null, convertedOld = null;

        if (oldMatch.Success)
        {
            var yy = oldMatch.Groups[1].Value;
            var ddd = oldMatch.Groups[2].Value;
            var serial = oldMatch.Groups[3].Value;
            var suffix = oldMatch.Groups[4].Value;

            birthYear = 1900 + int.Parse(yy);
            dayCode = int.Parse(ddd);
            nicFormat = "Old (9-Digit + V/X)";
            converted12 = $"{birthYear}{ddd}0{serial}";
            convertedOld = $"{yy}{ddd}{serial}{suffix}";
        }
        else if (newMatch.Success)
        {
            var yyyy = newMatch.Groups[1].Value;
            var ddd = newMatch.Groups[2].Value;
            var serial5 = newMatch.Groups[3].Value;

            birthYear = int.Parse(yyyy);
            if (birthYear < 1900 || birthYear > 2035)
            {
                return new NICDecodeResult { is_valid = false, cleaned_nic = cleaned, notes = new List<string> { $"Invalid birth year ({birthYear})." } };
            }
            dayCode = int.Parse(ddd);
            nicFormat = "New (12-Digit)";
            converted12 = cleaned;
            if (birthYear >= 1900 && birthYear <= 1999 && serial5.StartsWith("0"))
            {
                convertedOld = $"{yyyy[2..]}{ddd}{serial5[1..]}V";
            }
        }
        else
        {
            return new NICDecodeResult
            {
                is_valid = false,
                cleaned_nic = cleaned,
                notes = new List<string> { "NIC does not match Sri Lankan Old (9 digits + V/X) or New (12 digits) format." }
            };
        }

        string sex;
        int dayOfYear;
        if (dayCode >= 1 && dayCode <= 366)
        {
            sex = "Male";
            dayOfYear = dayCode;
        }
        else if (dayCode >= 501 && dayCode <= 866)
        {
            sex = "Female";
            dayOfYear = dayCode - 500;
        }
        else
        {
            return new NICDecodeResult
            {
                is_valid = false,
                nic_format = nicFormat,
                cleaned_nic = cleaned,
                notes = new List<string> { $"Invalid day-of-year code ({dayCode:D3}) in NIC number." }
            };
        }

        int remaining = dayOfYear;
        int month = 1, day = 1;
        foreach (var (m, daysInM) in MonthDays)
        {
            if (remaining <= daysInM)
            {
                month = m;
                day = remaining;
                break;
            }
            remaining -= daysInM;
        }

        DateOnly dob;
        try
        {
            dob = new DateOnly(birthYear, month, day);
        }
        catch
        {
            return new NICDecodeResult
            {
                is_valid = false,
                nic_format = nicFormat,
                cleaned_nic = cleaned,
                notes = new List<string> { $"Decoded date ({birthYear:D4}-{month:D2}-{day:D2}) is invalid." }
            };
        }

        var today = DateOnly.FromDateTime(DateTime.UtcNow);
        var age = today.Year - dob.Year;
        if (today < dob.AddYears(age)) age--;

        return new NICDecodeResult
        {
            is_valid = true,
            nic_format = nicFormat,
            cleaned_nic = cleaned,
            converted_12_digit_nic = converted12,
            converted_old_nic = convertedOld,
            derived_dob = dob.ToString("yyyy-MM-dd"),
            derived_sex = sex,
            age = age,
            notes = new List<string> { $"Valid {nicFormat} NIC. Decoded DOB: {dob:yyyy-MM-dd}, Sex: {sex}." }
        };
    }
}

// ----------------------------------------------------
// DTO Models (JSON Parity with Python FastAPI)
// ----------------------------------------------------
public class NICDecodeRequest
{
    public string nic_number { get; set; } = "";
}

public class NICDecodeResult
{
    public bool is_valid { get; set; }
    public string nic_format { get; set; } = "Unknown";
    public string cleaned_nic { get; set; } = "";
    public string? converted_12_digit_nic { get; set; }
    public string? converted_old_nic { get; set; }
    public string? derived_dob { get; set; }
    public string? derived_sex { get; set; }
    public int? age { get; set; }
    public List<string> notes { get; set; } = new();
}

public class FrontScanResponse
{
    public bool success { get; set; } = true;
    public string document_type { get; set; } = "ID Card";
    public string card_side { get; set; } = "Front";
    public string name { get; set; } = "";
    public string name_native { get; set; } = "";
    public string other_names { get; set; } = "";
    public string date_of_birth { get; set; } = "";
    public string sex { get; set; } = "";
    public string sex_native { get; set; } = "";
    public string id_card_no { get; set; } = "";
    public string birth_place { get; set; } = "";
    public string date_of_issue { get; set; } = "";
    public string address { get; set; } = "";
    public string address_native { get; set; } = "";
    public int processing_time_ms { get; set; } = 0;
    public NICDecodeResult? nic_decode { get; set; }
    public List<string> warnings { get; set; } = new();
}
