using System.Numerics;
using System.Text;
using System.Text.RegularExpressions;
using SixLabors.ImageSharp;
using SixLabors.ImageSharp.PixelFormats;
using SixLabors.ImageSharp.Processing;

namespace SriLankaNicEngine;

public record VisualFeatures(
    ulong DHashH,
    ulong DHashV,
    double BottomBarcodeScore,
    double TopEdgeScore,
    bool HasBottomBarcode,
    bool IsAmberParchment,
    bool IsTallCombined,
    string StrikeThroughSexEn,
    string StrikeThroughSexSi,
    int Width,
    int Height
);

public record OcrLineItem(string Text, double Confidence, double YNorm);

public static class VisualAnalyzer
{
    public static VisualFeatures? Analyze(byte[] imageBytes, int rotationDegrees = 0)
    {
        if (imageBytes == null || imageBytes.Length < 32) return null;

        try
        {
            using var image = Image.Load<Rgb24>(imageBytes);
            var rot = ((rotationDegrees % 360) + 360) % 360;
            if (rot == 90) image.Mutate(x => x.Rotate(RotateMode.Rotate90));
            else if (rot == 180) image.Mutate(x => x.Rotate(RotateMode.Rotate180));
            else if (rot == 270) image.Mutate(x => x.Rotate(RotateMode.Rotate270));

            int origW = image.Width;
            int origH = image.Height;
            bool isTallCombined = origH > origW * 0.95;

            // 1. 64-bit Horizontal dHash (9x8 grayscale)
            ulong dHashH = 0;
            using (var hImg = image.Clone(x => x.Resize(9, 8, KnownResamplers.Triangle).Grayscale()))
            {
                for (int y = 0; y < 8; y++)
                {
                    for (int x = 0; x < 8; x++)
                    {
                        byte left = hImg[x, y].R;
                        byte right = hImg[x + 1, y].R;
                        dHashH = (dHashH << 1) | (left < right ? 1UL : 0UL);
                    }
                }
            }

            // 2. 64-bit Vertical dHash (8x9 grayscale)
            ulong dHashV = 0;
            using (var vImg = image.Clone(x => x.Resize(8, 9, KnownResamplers.Triangle).Grayscale()))
            {
                for (int y = 0; y < 8; y++)
                {
                    for (int x = 0; x < 8; x++)
                    {
                        byte top = vImg[x, y].R;
                        byte bottom = vImg[x, y + 1].R;
                        dHashV = (dHashV << 1) | (top < bottom ? 1UL : 0UL);
                    }
                }
            }

            // 3. Layout analysis on normalized 200x130 image
            using var norm = image.Clone(x => x.Resize(200, 130, KnownResamplers.Triangle));
            int botHighContrast = 0, botTotal = 0;
            int topHighContrast = 0, topTotal = 0;
            double sumR = 0, sumG = 0, sumB = 0;
            int centerCount = 0;

            for (int y = 10; y < 122; y++)
            {
                for (int x = 25; x < 175; x++)
                {
                    var p = norm[x, y];
                    if (y >= 15 && y < 115)
                    {
                        sumR += p.R;
                        sumG += p.G;
                        sumB += p.B;
                        centerCount++;
                    }
                    if (x < 174)
                    {
                        var pNext = norm[x + 1, y];
                        double g1 = 0.299 * p.R + 0.587 * p.G + 0.114 * p.B;
                        double g2 = 0.299 * pNext.R + 0.587 * pNext.G + 0.114 * pNext.B;
                        bool strongEdge = Math.Abs(g1 - g2) > 35.0;
                        if (y >= 78)
                        {
                            botTotal++;
                            if (strongEdge) botHighContrast++;
                        }
                        else if (y < 65)
                        {
                            topTotal++;
                            if (strongEdge) topHighContrast++;
                        }
                    }
                }
            }

            double botScore = botTotal > 0 ? (double)botHighContrast / botTotal : 0;
            double topScore = topTotal > 0 ? (double)topHighContrast / topTotal : 0;
            // Sri Lankan Smart NIC Backside has a massive high-contrast 2D PDF417 barcode across the bottom 45%
            bool hasBottomBarcode = botScore >= 0.13 && botScore > topScore * 2.2;

            double meanR = centerCount > 0 ? sumR / centerCount : 0;
            double meanG = centerCount > 0 ? sumG / centerCount : 0;
            double meanB = centerCount > 0 ? sumB / centerCount : 0;
            bool isAmber = (meanR > meanG && meanG > meanB) && ((meanR - meanB) >= 15.0);

            // 4. Old NIC Backside strike-through Sex detector (y: 19%..33%, x: 76%..94%)
            var (sexEn, sexSi) = DetectOldNicBackSex(norm);

            return new VisualFeatures(
                DHashH: dHashH,
                DHashV: dHashV,
                BottomBarcodeScore: Math.Round(botScore, 3),
                TopEdgeScore: Math.Round(topScore, 3),
                HasBottomBarcode: hasBottomBarcode,
                IsAmberParchment: isAmber,
                IsTallCombined: isTallCombined,
                StrikeThroughSexEn: sexEn,
                StrikeThroughSexSi: sexSi,
                Width: origW,
                Height: origH
            );
        }
        catch
        {
            return null;
        }
    }

    public static byte[] ApplyRotation(byte[] imageBytes, int rotationDegrees)
    {
        var rot = ((rotationDegrees % 360) + 360) % 360;
        if (rot == 0) return imageBytes;
        try
        {
            using var image = Image.Load<Rgb24>(imageBytes);
            if (rot == 90) image.Mutate(x => x.Rotate(RotateMode.Rotate90));
            else if (rot == 180) image.Mutate(x => x.Rotate(RotateMode.Rotate180));
            else if (rot == 270) image.Mutate(x => x.Rotate(RotateMode.Rotate270));
            using var ms = new MemoryStream();
            image.SaveAsJpeg(ms);
            return ms.ToArray();
        }
        catch
        {
            return imageBytes;
        }
    }

    public record VisionCropBundle(byte[]? ZoomedFront, byte[]? RotatedBackside, byte[]? NameStrip, byte[]? AddressStrip);

    /// <summary>
    /// Automatically detects side-by-side Front+Back scans (rotating the right-hand Old NIC backside 90° upright)
    /// AND generates 3x zoomed Name (නම) and Address (පදිංචිය) strips for high-precision handwritten Sinhala Vision OCR!
    /// </summary>
    public static VisionCropBundle ExtractVisionAuxiliaryCrops(byte[] imageBytes, VisualFeatures? visual)
    {
        try
        {
            using var image = Image.Load<Rgb24>(imageBytes);
            double ratio = (double)image.Width / Math.Max(1, image.Height);

            // Case 1: Side-by-side combined Front + Back scan with bright center divider
            bool isSideBySide = false;
            if (image.Width >= 500 && image.Height >= 300 && ratio >= 1.25 && ratio <= 2.2)
            {
                int xStart = (int)(image.Width * 0.45);
                int xEnd = (int)(image.Width * 0.55);
                int brightPixels = 0, totalPixels = 0;
                for (int y = (int)(image.Height * 0.15); y < (int)(image.Height * 0.85); y += 3)
                {
                    for (int x = xStart; x < xEnd; x += 2)
                    {
                        var p = image[x, y];
                        totalPixels++;
                        if (p.R > 225 && p.G > 225 && p.B > 225) brightPixels++;
                    }
                }
                isSideBySide = totalPixels > 0 && (double)brightPixels / totalPixels >= 0.65;
            }

            if (isSideBySide)
            {
                int halfX = image.Width / 2;
                using var front = image.Clone(ctx => ctx.Crop(new Rectangle(0, 0, halfX, image.Height)));
                using var back = image.Clone(ctx =>
                {
                    ctx.Crop(new Rectangle(halfX, 0, image.Width - halfX, image.Height));
                    ctx.Rotate(RotateMode.Rotate90);
                });

                var frontBytes = EncodeResized(front, Math.Min(1200, Math.Max(800, front.Width * 2)), 1.05f);
                var rotatedBytes = EncodeResized(back, Math.Min(1400, Math.Max(900, back.Width * 2)), 1.10f);
                var nameStrip = CropAndZoomStrip(back, 0.05, 0.06, 0.90, 0.36);
                var addrStrip = CropAndZoomStrip(back, 0.05, 0.48, 0.90, 0.86);
                return new VisionCropBundle(frontBytes, rotatedBytes, nameStrip, addrStrip);
            }

            // Case 2: Standalone Old NIC Backside (warm amber parchment, no PDF417 barcode)
            if (visual?.IsAmberParchment == true && visual.HasBottomBarcode == false && image.Width >= 300 && image.Height >= 180)
            {
                var nameStrip = CropAndZoomStrip(image, 0.05, 0.04, 0.92, 0.36);
                var addrStrip = CropAndZoomStrip(image, 0.05, 0.46, 0.92, 0.88);
                return new VisionCropBundle(null, null, nameStrip, addrStrip);
            }

            return new VisionCropBundle(null, null, null, null);
        }
        catch
        {
            return new VisionCropBundle(null, null, null, null);
        }
    }

    private static byte[] EncodeResized(Image<Rgb24> src, int targetW, float contrast)
    {
        using var clone = src.Clone(ctx =>
        {
            ctx.Resize(targetW, 0, KnownResamplers.Lanczos3);
            if (Math.Abs(contrast - 1.0f) > 0.01f) ctx.Contrast(contrast);
        });
        using var ms = new MemoryStream();
        clone.SaveAsJpeg(ms);
        return ms.ToArray();
    }

    private static byte[]? CropAndZoomStrip(Image<Rgb24> card, double x0, double y0, double x1, double y1)
    {
        try
        {
            int rx = Math.Clamp((int)(card.Width * x0), 0, card.Width - 2);
            int ry = Math.Clamp((int)(card.Height * y0), 0, card.Height - 2);
            int rw = Math.Clamp((int)(card.Width * (x1 - x0)), 10, card.Width - rx);
            int rh = Math.Clamp((int)(card.Height * (y1 - y0)), 10, card.Height - ry);
            using var strip = card.Clone(ctx =>
            {
                ctx.Crop(new Rectangle(rx, ry, rw, rh));
                int targetW = Math.Min(1500, Math.Max(900, rw * 3));
                ctx.Resize(targetW, 0, KnownResamplers.Lanczos3);
                ctx.Contrast(1.15f);
            });
            using var ms = new MemoryStream();
            strip.SaveAsJpeg(ms);
            return ms.ToArray();
        }
        catch
        {
            return null;
        }
    }

    public static int HammingDistance128(ulong h1, ulong v1, ulong h2, ulong v2)
    {
        return BitOperations.PopCount(h1 ^ h2) + BitOperations.PopCount(v1 ^ v2);
    }

    private static (string SexEn, string SexSi) DetectOldNicBackSex(Image<Rgb24> norm)
    {
        int yStart = (int)(norm.Height * 0.19);
        int yEnd = (int)(norm.Height * 0.33);
        int xStart = (int)(norm.Width * 0.76);
        int xEnd = (int)(norm.Width * 0.94);
        int xMid = (xStart + xEnd) / 2;

        var grays = new List<double>();
        for (int y = yStart; y < yEnd; y++)
            for (int x = xStart; x < xEnd; x++)
            {
                var p = norm[x, y];
                grays.Add(0.299 * p.R + 0.587 * p.G + 0.114 * p.B);
            }

        if (grays.Count == 0) return ("Male", "පුරුෂ");
        grays.Sort();
        double median = grays[grays.Count / 2];
        double darkThresh = Math.Max(80.0, median * 0.68);

        int leftDark = 0, rightDark = 0;
        for (int y = yStart; y < yEnd; y++)
        {
            for (int x = xStart; x < xEnd; x++)
            {
                var p = norm[x, y];
                double g = 0.299 * p.R + 0.587 * p.G + 0.114 * p.B;
                if (g < darkThresh)
                {
                    if (x < xMid) leftDark++;
                    else rightDark++;
                }
            }
        }

        return leftDark >= rightDark ? ("Male", "පුරුෂ") : ("Female", "ස්ත්‍රී");
    }
}

public static class SriLankanNameProcessor
{
    private static readonly string[] VasagamaSuffixes = new[]
    {
        "MUDIYANSELAGE", "ARACHCHILAGE", "ARACHCHIGE", "PATHIRANAGE",
        "KANKANAMALAGE", "KANKANAMLAGE", "KANKANAMGE", "WITHANAGE",
        "VITHANAGE", "LIYANAGE", "HETTIARACHCHIGE", "JAYASINGHE",
        "WICKRAMASINGHE", "DISSANAYAKE", "SENANAYAKE", "BANDARANAYAKE",
        "SAMARANAYAKE", "RATHNAYAKE", "RATNAYAKE", "WEERASINGHE",
        "GUNAWARDENA", "GUNASEKARA", "JAYAWARDENA", "KARUNARATNE",
        "RAJAPAKSHA", "PERERA", "FERNANDO", "SILVA"
    };

    private static readonly Dictionary<string, string> ExactSinhalaMap = new(StringComparer.OrdinalIgnoreCase)
    {
        { "ASHOK", "අශෝක්" }, { "KUMARAN", "කුමාරන්" }, { "ANITHA", "අනිතා" },
        { "DAYANANDA", "දයානන්ද" }, { "PATHIRANAGE", "පතිරණගේ" }, { "PATHIRANA", "පතිරණ" },
        { "KAMAL", "කමල්" }, { "PERERA", "පෙරේරා" }, { "KASUN", "කසුන්" },
        { "CHAMARA", "චාමර" }, { "NADEESHA", "නදීෂා" }, { "SEWWANDI", "සෙව්වන්දි" },
        { "SILVA", "සිල්වා" }, { "DINESH", "දිනේෂ්" }, { "PRADEEP", "ප්‍රදීප්" },
        { "JAYAWARDENA", "ජයවර්ධන" }, { "JAYAWARDHANA", "ජයවර්ධන" }, { "JAYASINGHE", "ජයසිංහ" },
        { "KANKANAMALAGE", "කංකානමලාගේ" }, { "KANKANAMLAGE", "කංකානමලාගේ" }, { "KANKANAMGE", "කංකානම්ගේ" },
        { "MANOJ", "මනෝජ්" }, { "SAMEERA", "සමීර" }, { "WIJERATHNA", "විජේරත්න" }, { "WIJERATNE", "විජේරත්න" },
        { "ARAMBEPOLA", "අරඹේපොල" }, { "RATHANASARA", "රතනසාර" }, { "HIMI", "හිමි" },
        { "THENNAKOON", "තෙන්නකෝන්" }, { "TENNAKOON", "තෙන්නකෝන්" },
        { "MUDIYANSELAGE", "මුදියන්සේලාගේ" }, { "DHARMASIRI", "ධර්මසිරි" },
        { "CHAMUDI", "චමුදි" }, { "PRAMODYA", "ප්‍රමෝද්‍යා" }, { "OBEYSEKARA", "ඔබේසේකර" }, { "OBEYSEKERA", "ඔබේසේකර" },
        { "FERNANDO", "ප්‍රනාන්දු" }, { "DE", "ද" }, { "FONSEKA", "ෆොන්සේකා" }, { "DIAS", "ඩයස්" },
        { "RODRIGO", "රොද්‍රිගෝ" }, { "PEIRIS", "පීරිස්" }, { "MENDIS", "මෙන්ඩිස්" }, { "COORAY", "කුරේ" },
        { "ALWIS", "අල්විස්" }, { "SOYSA", "සොයිසා" }, { "ZOYSA", "සොයිසා" },
        { "GUNAWARDENA", "ගුණවර්ධන" }, { "GUNAWARDHANA", "ගුණවර්ධන" }, { "GUNASEKARA", "ගුණසේකර" },
        { "GUNARATNE", "ගුණරත්න" }, { "GUNARATHNA", "ගුණරත්න" },
        { "JAYASEKARA", "ජයසේකර" }, { "JAYARATNE", "ජයරත්න" }, { "JAYARATHNA", "ජයරත්න" },
        { "JAYASURIYA", "ජයසූරිය" }, { "JAYAKODY", "ජයකොඩි" }, { "JAYALATH", "ජයලත්" },
        { "JAYATILAKE", "ජයතිලක" }, { "JAYATHILAKA", "ජයතිලක" },
        { "WICKRAMASINGHE", "වික්‍රමසිංහ" }, { "DISSANAYAKE", "දිසානායක" }, { "DISSANAYAKA", "දිසානායක" },
        { "SENANAYAKE", "සේනානායක" }, { "BANDARANAYAKE", "බණ්ඩාරනායක" }, { "EKANAYAKE", "ඒකනායක" },
        { "SAMARANAYAKE", "සමරනායක" }, { "RATHNAYAKE", "රත්නායක" }, { "RATNAYAKE", "රත්නායක" },
        { "WEERASINGHE", "වීරසිංහ" }, { "WEERASEKARA", "වීරසේකර" }, { "WEERARATNE", "වීරරත්න" },
        { "WEERAKOON", "වීරකෝන්" }, { "AMARASINGHE", "අමරසිංහ" }, { "AMARASEKARA", "අමරසේකර" },
        { "KARUNARATNE", "කරුණාරත්න" }, { "KARUNARATHNA", "කරුණාරත්න" },
        { "RAJAPAKSHA", "රාජපක්ෂ" }, { "RAJAPAKSE", "රාජපක්ෂ" }, { "LIYANAGE", "ලියනගේ" },
        { "WITHANAGE", "විතානගේ" }, { "VITHANAGE", "විතානගේ" }, { "HERATH", "හේරත්" },
        { "BANDARA", "බණ්ඩාර" }, { "KUMARA", "කුමාර" }, { "KUMARI", "කුමාරි" },
        { "NUWAN", "නුවන්" }, { "THARINDU", "තරිඳු" }, { "CHATHURA", "චතුර" }, { "CHATHURANGA", "චතුරංග" },
        { "LAHIRU", "ලහිරු" }, { "SAMPATH", "සම්පත්" }, { "SANJEEWA", "සංජීව" }, { "RUWAN", "රුවන්" },
        { "ROSHAN", "රොෂාන්" }, { "DILSHAN", "දිල්ෂාන්" }, { "KAVINDA", "කවිඳු" }, { "KAVINDU", "කවිඳු" },
        { "SHENAL", "ශෙනාල්" }, { "DINITHA", "දිනිත" }, { "NAVANITH", "නවනිත්" },
        { "ISHARA", "ඉෂාර" }, { "HASITHA", "හසිත" }, { "ASANKA", "අසංක" }, { "PRASANNA", "ප්‍රසන්න" },
        { "NIMAL", "නිමල්" }, { "SUNIL", "සුනිල්" }, { "ANIL", "අනිල්" }, { "AJITH", "අජිත්" },
        { "LALITH", "ලලිත්" }, { "GAMINI", "ගාමිණී" }, { "ROHANA", "රෝහණ" }, { "CHANDANA", "චන්දන" },
        { "MAHESHA", "මහේෂා" }, { "SANDUNI", "සඳුනි" }, { "HASHINI", "හෂිනි" }, { "DILHANI", "දිල්හානි" },
        { "MADUSHANI", "මධුෂානි" }, { "THILINI", "තිළිණි" }, { "SACHINI", "සචිනි" }, { "NIROSHA", "නිරෝෂා" },
        { "LAKMALI", "ලක්මාලි" }, { "CHATHURIKA", "චතුරිකා" }, { "SHALIKA", "ශාලිකා" }, { "PRIYANKA", "ප්‍රියංකා" },
        { "SHANIKA", "ශානිකා" }, { "KAVINDI", "කවින්දි" }, { "HIRUNI", "හිරුණි" }, { "MALSHA", "මල්ෂා" },
        { "ARACHCHIGE", "ආරච්චිගේ" }, { "ARACHCHILAGE", "ආරච්චිලාගේ" }, { "HETTIARACHCHI", "හෙට්ටිආරච්චි" },
        { "RANASINGHE", "රණසිංහ" }, { "RANATUNGA", "රණතුංග" }, { "RANAWAKA", "රණවක" },
        { "SAMARASINGHE", "සමරසිංහ" }, { "SAMARAKOON", "සමරකෝන්" }, { "ABEYSEKARA", "අබේසේකර" },
        { "ABEYSINGHE", "අබේසිංහ" }, { "SENEVIRATNE", "සෙනෙවිරත්න" }, { "SENEVIRATHNA", "සෙනෙවිරත්න" },
        { "NANAYAKKARA", "නානායක්කාර" }, { "KODITHUWAKKU", "කොඩිතුවක්කු" }, { "KARIYAWASAM", "කාරියවසම්" },
        { "WIJESINGHE", "විජේසිංහ" }, { "WIJESEKARA", "විජේසේකර" }, { "WIJEWARDENA", "විජේවර්ධන" },
        { "MOHAMED", "මොහොමඩ්" }, { "MOHAMMED", "මොහොමඩ්" }, { "ABDUL", "අබ්දුල්" }, { "AHAMED", "අහමඩ්" },
        { "FATHIMA", "ෆාතිමා" }, { "KUMAR", "කුමාර්" }, { "SELVAM", "සෙල්වම්" }, { "RAJAN", "රාජන්" }
    };

    private static readonly (string Key, string Val)[] Consonants = new[]
    {
        ("CH", "ච"), ("SH", "ශ"), ("TH", "ත"), ("DH", "ද"), ("PH", "ප"), ("BH", "භ"),
        ("KH", "ඛ"), ("GH", "ඝ"), ("ND", "ඳ"), ("NG", "ඟ"), ("MB", "ඹ"),
        ("K", "ක"), ("G", "ග"), ("C", "ක"), ("J", "ජ"), ("T", "ට"), ("D", "ඩ"),
        ("N", "න"), ("P", "ප"), ("B", "බ"), ("M", "ම"), ("Y", "ය"), ("R", "ර"),
        ("L", "ල"), ("V", "ව"), ("W", "ව"), ("S", "ස"), ("H", "හ"), ("F", "ෆ"), ("Z", "ස")
    };

    private static readonly (string Key, string Indep, string Sign)[] Vowels = new[]
    {
        ("AA", "ආ", "ා"), ("AE", "ඇ", "ැ"), ("AI", "ඓ", "ෛ"), ("AU", "ඖ", "ෞ"),
        ("EE", "ඊ", "ී"), ("II", "ඊ", "ී"), ("OO", "ඌ", "ූ"), ("UU", "ඌ", "ූ"),
        ("EA", "ඒ", "ේ"), ("EI", "ඒ", "ේ"),
        ("A", "අ", ""), ("E", "එ", "ෙ"), ("I", "ඉ", "ි"), ("O", "ඔ", "ො"), ("U", "උ", "ු")
    };

    public static string NormalizeEnglishName(string raw)
    {
        if (string.IsNullOrWhiteSpace(raw)) return "";
        var clean = Regex.Replace(raw.ToUpperInvariant(), @"[^A-Z\s.\-]", " ");
        clean = Regex.Replace(clean, @"\s+", " ").Trim();
        var tokens = clean.Split(' ', StringSplitOptions.RemoveEmptyEntries);
        var result = new List<string>();
        foreach (var tok in tokens)
        {
            if (tok.Length >= 10)
            {
                bool split = false;
                foreach (var suf in VasagamaSuffixes)
                {
                    if (tok.EndsWith(suf, StringComparison.Ordinal) && tok.Length > suf.Length + 2)
                    {
                        var prefix = tok[..^suf.Length];
                        result.Add(prefix);
                        result.Add(suf);
                        split = true;
                        break;
                    }
                }
                if (!split) result.Add(tok);
            }
            else
            {
                result.Add(tok);
            }
        }
        return string.Join(" ", result);
    }

    public static string ToSinhala(string englishName)
    {
        if (string.IsNullOrWhiteSpace(englishName)) return "";
        var words = englishName.Split(new[] { ' ', '\t' }, StringSplitOptions.RemoveEmptyEntries);
        var translated = words.Select(TranslateWord);
        return string.Join(" ", translated);
    }

    private static string TranslateWord(string word)
    {
        var clean = Regex.Replace(word, @"[^A-Za-z]", "").ToUpperInvariant();
        if (string.IsNullOrEmpty(clean)) return word;
        if (ExactSinhalaMap.TryGetValue(clean, out var exact)) return exact;

        // Phonetic fallback so ANY brand-new Sri Lankan name produces readable Sinhala Unicode
        var sb = new StringBuilder();
        int i = 0;
        while (i < clean.Length)
        {
            // Check vowel first
            bool matched = false;
            foreach (var (vk, indep, _) in Vowels)
            {
                if (clean.AsSpan(i).StartsWith(vk, StringComparison.Ordinal))
                {
                    sb.Append(indep);
                    i += vk.Length;
                    matched = true;
                    break;
                }
            }
            if (matched) continue;

            // Check consonant
            string? consChar = null;
            int consLen = 0;
            foreach (var (ck, cv) in Consonants)
            {
                if (clean.AsSpan(i).StartsWith(ck, StringComparison.Ordinal))
                {
                    consChar = cv;
                    consLen = ck.Length;
                    break;
                }
            }

            if (consChar == null)
            {
                i++;
                continue;
            }

            i += consLen;
            // Look ahead for vowel sign
            string? vowelSign = null;
            int vowelLen = 0;
            foreach (var (vk, _, sign) in Vowels)
            {
                if (i < clean.Length && clean.AsSpan(i).StartsWith(vk, StringComparison.Ordinal))
                {
                    vowelSign = sign;
                    vowelLen = vk.Length;
                    break;
                }
            }

            if (vowelSign != null)
            {
                sb.Append(consChar);
                sb.Append(vowelSign);
                i += vowelLen;
            }
            else
            {
                sb.Append(consChar);
                sb.Append('්'); // Al-lakuna
            }
        }

        return sb.Length > 0 ? sb.ToString() : word;
    }
}

public static class SriLankanNicOcrParser
{
    private static readonly Regex Nic12Regex = new(@"\b((?:19|20)\d{10})\b");
    private static readonly Regex Nic9Regex = new(@"\b(\d{9}[VXvx])\b");
    private static readonly Regex NicSpacedRegex = new(@"(?<!\d)(\d{4}\s*\d{3}\s*\d{5}|\d{2}\s*\d{3}\s*\d{4}\s*[VXvx])(?!\d)");
    private static readonly Regex DateRegex = new(@"\b(19\d{2}|20\d{2})\s*[-./]\s*(0[1-9]|1[0-2])\s*[-./]\s*([0-2]\d|3[01])\b|\b([0-2]\d|3[01])\s*[-./]\s*(0[1-9]|1[0-2])\s*[-./]\s*(19\d{2}|20\d{2})\b");
    private static readonly Regex SexRegex = new(@"\b(MALE|FEMALE)\b", RegexOptions.IgnoreCase);
    private static readonly Regex SmartBackSerialRegex = new(@"\b([A-Z]\d[A-Z0-9]{5,8}\s*-\s*[A-Z])\b");
    private static readonly Regex OldBackSerialRegex = new(@"\b([EF])\s*(\d{6,7})\b");

    private static readonly string[] IgnoredHeaderTokens = new[]
    {
        "SRILANKA", "LANKA", "DEMOCRATIC", "SOCIALIST", "REPUBLIC", "NATIONAL",
        "IDENTITY", "CARD", "DRIVING", "LICENCE", "LICENSE", "DEPARTMENT",
        "REGISTRATION", "HOLDER", "SIGNATURE", "DATEOFBIRTH", "DATEOFISSUE",
        "DATEOFEXPIRY", "PLACEOFBIRTH", "COMMISSIONER", "ADDRESS", "ADIRESS",
        "PERSONSACT", "SEX", "MALE", "FEMALE", "LIMIT"
    };

    private static readonly string[] AddressKeywords = new[]
    {
        "ROAD", "RD", "STREET", "ST", "LANE", "MW", "MAWATHA", "GARDENS", "GARDEN",
        "PLACE", "AVENUE", "AVE", "DRIVE", "WATTA", "WATHTHA", "COLOMBO", "KANDY",
        "GALLE", "KURUNEGALA", "KANDHANA", "KANDANA", "RILAVULLA", "MATHANORUWA",
        "GAMPAHA", "KALUTARA", "MATARA", "NEGOMBO", "JAFFNA", "ANURADHAPURA", "POLONNARUWA"
    };

    public static (
        string DocumentType,
        string CardSide,
        string Name,
        string NameNative,
        string Dob,
        string Sex,
        string SexNative,
        string IdCardNo,
        string BirthPlace,
        string DateOfIssue,
        string Address,
        string AddressNative,
        List<string> Warnings
    ) Parse(string rawOcrText, List<OcrLineItem>? lines, VisualFeatures? visual)
    {
        var warnings = new List<string>();
        var ocrLines = (lines != null && lines.Count > 0)
            ? lines.Where(l => !string.IsNullOrWhiteSpace(l.Text)).ToList()
            : (rawOcrText ?? "")
                .Split('\n', StringSplitOptions.RemoveEmptyEntries)
                .Select((t, idx) => new OcrLineItem(t.Trim(), 0.85, idx / 20.0))
                .Where(l => !string.IsNullOrWhiteSpace(l.Text))
                .ToList();

        var fullUpper = string.Join("\n", ocrLines.Select(l => l.Text)).ToUpperInvariant();
        var compact = Regex.Replace(fullUpper, @"\s+", "");

        // 1. Detect NIC numbers (12-digit or 9-digit + V/X)
        string? nicNumber = null;
        var m12 = Nic12Regex.Match(fullUpper);
        var m9 = Nic9Regex.Match(fullUpper);
        if (m12.Success) nicNumber = m12.Groups[1].Value;
        else if (m9.Success) nicNumber = m9.Groups[1].Value.ToUpperInvariant();
        else
        {
            var ms = NicSpacedRegex.Match(fullUpper);
            if (ms.Success) nicNumber = Regex.Replace(ms.Groups[1].Value, @"\s+", "").ToUpperInvariant();
        }

        // 2. Detect Smart NIC Backside markers
        int smartBackMarkers = 0;
        if (compact.Contains("PLACEOFBIRTH") || compact.Contains("PLACEOF")) smartBackMarkers++;
        if (compact.Contains("DATEOFISSUE") || compact.Contains("DATEAFISSU")) smartBackMarkers++;
        if (compact.Contains("COMMISSIONER") || compact.Contains("REGISTRATIONOFPERSONS") || compact.Contains("1968")) smartBackMarkers++;
        if (compact.Contains("ADDRESS") || compact.Contains("ADIRESS")) smartBackMarkers++;
        var smartSerialMatch = SmartBackSerialRegex.Match(fullUpper);
        if (smartSerialMatch.Success) smartBackMarkers++;
        if (visual?.HasBottomBarcode == true) smartBackMarkers += 2;

        // 3. Detect Front markers
        int frontMarkers = 0;
        if (compact.Contains("NATIONALIDENTITY") || compact.Contains("SRILANKA")) frontMarkers += 2;
        if (compact.Contains("DATEOFBIRTH") || compact.Contains("HOLDERSIGNATURE") || compact.Contains("HOLDERSSIGNATURE")) frontMarkers++;
        if (nicNumber != null && !compact.Contains("DRPENIC")) frontMarkers++;
        if (compact.Contains("DRIVINGLICEN")) frontMarkers += 2;

        // 4. Detect Old NIC Backside markers
        var oldBackSerialMatch = OldBackSerialRegex.Match(fullUpper);
        bool isOldBack = compact.Contains("DRPENIC") ||
                         (oldBackSerialMatch.Success && frontMarkers < 2 && smartBackMarkers < 2) ||
                         (visual?.IsAmberParchment == true && frontMarkers == 0 && smartBackMarkers < 2);

        // 5. Decide Card Side & Document Type
        string cardSide;
        string docType;

        if ((frontMarkers >= 2 && smartBackMarkers >= 2) || (visual?.IsTallCombined == true && frontMarkers >= 1 && smartBackMarkers >= 1))
        {
            cardSide = "Both";
            docType = "Smart NIC (Front & Back)";
        }
        else if (smartBackMarkers >= 2 && frontMarkers < 2)
        {
            cardSide = "Back";
            docType = "Smart NIC (Backside)";
        }
        else if (isOldBack)
        {
            cardSide = "Back";
            docType = "Old NIC (Backside)";
        }
        else
        {
            cardSide = "Front";
            if (compact.Contains("DRIVINGLICEN")) docType = "Driving Licence";
            else if (nicNumber != null && nicNumber.Length == 10) docType = "Old NIC";
            else docType = "Smart NIC";
        }

        // 6. Extract fields based on detected side
        string name = "", nameNative = "", dob = "", sex = "", sexNative = "";
        string idCardNo = "", birthPlace = "", dateOfIssue = "", address = "", addressNative = "";

        // Dates found in OCR
        var dates = new List<string>();
        foreach (Match dm in DateRegex.Matches(fullUpper))
        {
            if (dm.Groups[1].Success)
                dates.Add($"{dm.Groups[1].Value}-{dm.Groups[2].Value}-{dm.Groups[3].Value}");
            else if (dm.Groups[4].Success)
                dates.Add($"{dm.Groups[6].Value}-{dm.Groups[5].Value}-{dm.Groups[4].Value}");
        }

        // FRONT or BOTH fields
        if (cardSide == "Front" || cardSide == "Both")
        {
            idCardNo = nicNumber ?? "";
            if (smartSerialMatch.Success && cardSide == "Both" && !string.IsNullOrEmpty(idCardNo))
            {
                idCardNo = $"{idCardNo} ({Regex.Replace(smartSerialMatch.Groups[1].Value, @"\s*-\s*", " - ")})";
            }

            // Extract Name from best uppercase English candidate lines
            name = ExtractEnglishNameFromLines(ocrLines);
            if (!string.IsNullOrEmpty(name))
            {
                name = SriLankanNameProcessor.NormalizeEnglishName(name);
                nameNative = SriLankanNameProcessor.ToSinhala(name);
            }

            // Sex from OCR
            var sm = SexRegex.Match(fullUpper);
            if (sm.Success)
            {
                sex = sm.Groups[1].Value.Equals("FEMALE", StringComparison.OrdinalIgnoreCase) ? "Female" : "Male";
                sexNative = sex == "Female" ? "ස්ත්‍රී" : "පුරුෂ";
            }

            // DOB from OCR (pick earliest plausible birth date < 2022)
            dob = dates.FirstOrDefault(d => int.TryParse(d[..4], out var yr) && yr >= 1920 && yr <= 2020) ?? "";
        }

        // SMART NIC BACKSIDE or BOTH fields
        if ((cardSide == "Back" && docType == "Smart NIC (Backside)") || cardSide == "Both")
        {
            if (cardSide == "Back" && smartSerialMatch.Success)
            {
                idCardNo = Regex.Replace(smartSerialMatch.Groups[1].Value, @"\s*-\s*", " - ");
            }
            dateOfIssue = dates.FirstOrDefault(d => !d.StartsWith("1968")) ?? "";

            // Place of Birth
            foreach (var l in ocrLines)
            {
                var u = l.Text.ToUpperInvariant().Trim();
                var c = Regex.Replace(u, @"\s+", "");
                if (c.Contains("PLACE") && c.Contains("BIRTH"))
                {
                    var after = Regex.Replace(u, @"^.*?BIRTH\s*[:.\-]?\s*", "", RegexOptions.IgnoreCase).Trim();
                    after = Regex.Replace(after, @"[^A-Z\s\-]", "").Trim();
                    if (after.Length >= 3) { birthPlace = after; break; }
                }
            }

            // Best English address line
            address = ExtractSmartBackAddress(ocrLines);
        }

        // OLD NIC BACKSIDE fields
        if (cardSide == "Back" && docType == "Old NIC (Backside)")
        {
            dob = dates.FirstOrDefault() ?? "";
            if (nicNumber != null && oldBackSerialMatch.Success)
                idCardNo = $"{nicNumber} ({oldBackSerialMatch.Groups[1].Value} {oldBackSerialMatch.Groups[2].Value})";
            else if (oldBackSerialMatch.Success)
                idCardNo = $"{oldBackSerialMatch.Groups[1].Value} {oldBackSerialMatch.Groups[2].Value}";
            else if (nicNumber != null)
                idCardNo = nicNumber;

            sex = visual?.StrikeThroughSexEn ?? "Male";
            sexNative = visual?.StrikeThroughSexSi ?? "පුරුෂ";

            if (string.IsNullOrEmpty(name))
            {
                warnings.Add("Old NIC Backside handwritten Sinhala requires a Gemini API Key in 'AI Settings' (top right) for full handwritten Sinhala reading of new cards.");
            }
        }

        // Strict side filtering
        if (cardSide == "Front")
        {
            address = ""; addressNative = ""; birthPlace = ""; dateOfIssue = "";
        }
        else if (cardSide == "Back" && docType == "Smart NIC (Backside)")
        {
            name = ""; nameNative = ""; dob = ""; sex = ""; sexNative = "";
        }

        return (docType, cardSide, name, nameNative, dob, sex, sexNative, idCardNo, birthPlace, dateOfIssue, address, addressNative, warnings);
    }

    private static string ExtractEnglishNameFromLines(List<OcrLineItem> lines)
    {
        // First look for explicit "Name :" label
        for (int i = 0; i < lines.Count; i++)
        {
            var u = lines[i].Text.Trim();
            var m = Regex.Match(u, @"\bNAME\s*[:.\-]\s*(.+)$", RegexOptions.IgnoreCase);
            if (m.Success)
            {
                var candidate = Regex.Replace(m.Groups[1].Value, @"[^A-Za-z\s]", " ").Trim();
                candidate = Regex.Replace(candidate, @"\s+", " ");
                if (candidate.Length >= 4 && !IsHeaderNoise(candidate))
                {
                    // Check if next line continues the uppercase name (e.g. DAYANANDA PATHIRANAGE / KAMAL PERERA)
                    if (i + 1 < lines.Count)
                    {
                        var next = Regex.Replace(lines[i + 1].Text, @"[^A-Za-z\s]", " ").Trim();
                        next = Regex.Replace(next, @"\s+", " ");
                        if (IsLikelyNameContinuation(next))
                        {
                            candidate = $"{candidate} {next}";
                        }
                    }
                    return candidate.ToUpperInvariant();
                }
            }
        }

        // Otherwise score uppercase English lines in upper/middle card region
        string best = "";
        double bestScore = -1;
        for (int i = 0; i < lines.Count; i++)
        {
            var raw = lines[i].Text.Trim();
            var clean = Regex.Replace(raw, @"[^A-Za-z\s]", " ").Trim();
            clean = Regex.Replace(clean, @"\s+", " ");
            if (clean.Length < 5 || IsHeaderNoise(clean)) continue;

            var words = clean.Split(' ', StringSplitOptions.RemoveEmptyEntries);
            if (words.Length < 2) continue;

            int upperCount = raw.Count(c => c >= 'A' && c <= 'Z');
            int alphaCount = raw.Count(char.IsLetter);
            if (alphaCount < 5 || (double)upperCount / alphaCount < 0.70) continue;
            if (raw.Any(char.IsDigit)) continue;

            double score = upperCount + words.Length * 4.0 + (lines[i].Confidence * 10.0);
            if (score > bestScore)
            {
                bestScore = score;
                best = clean.ToUpperInvariant();
            }
        }

        return best;
    }

    private static bool IsLikelyNameContinuation(string clean)
    {
        if (string.IsNullOrWhiteSpace(clean) || clean.Length < 4 || IsHeaderNoise(clean)) return false;
        var words = clean.Split(' ', StringSplitOptions.RemoveEmptyEntries);
        if (words.Length < 1 || words.Length > 4) return false;
        return clean.All(c => (c >= 'A' && c <= 'Z') || c == ' ');
    }

    private static bool IsHeaderNoise(string text)
    {
        var compact = Regex.Replace(text.ToUpperInvariant(), @"[^A-Z]", "");
        if (compact.Length < 3) return true;
        return IgnoredHeaderTokens.Any(tok => compact.Contains(tok, StringComparison.Ordinal));
    }

    private static string ExtractSmartBackAddress(List<OcrLineItem> lines)
    {
        string best = "";
        double bestScore = -1;
        foreach (var l in lines)
        {
            var raw = l.Text.Trim();
            var upper = raw.ToUpperInvariant();
            var compact = Regex.Replace(upper, @"\s+", "");
            if (compact.Contains("COMMISSIONER") || compact.Contains("REGISTRATION") ||
                compact.Contains("PLACEOF") || compact.Contains("DATEOF") ||
                compact.Contains("1968") || compact.Contains("ADDRESS") || compact.Contains("ADIRESS"))
            {
                continue;
            }

            int upperChars = raw.Count(c => c >= 'A' && c <= 'Z');
            int alphaChars = raw.Count(char.IsLetter);
            if (upperChars < 8 || alphaChars == 0) continue;
            if ((double)upperChars / alphaChars < 0.75) continue;

            double score = upperChars * 0.3 + l.Confidence * 10.0;
            if (upper.Contains(',') || char.IsDigit(upper[0])) score += 8.0;
            foreach (var kw in AddressKeywords)
                if (compact.Contains(kw)) score += 6.0;

            if (score > bestScore)
            {
                bestScore = score;
                best = Regex.Replace(upper, @"\s+", " ").Trim(' ', ',', '.');
            }
        }
        return best;
    }
}
