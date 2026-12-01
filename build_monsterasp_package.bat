@echo off
setlocal
echo ===================================================================
echo   Packaging Sri Lanka ID Card Scanner for MonsterASP.NET
echo ===================================================================

REM 1. Copy latest HTML, CSS, JS, samples, and self-hosted OCR assets to wwwroot
if not exist "aspnet\wwwroot\static" mkdir "aspnet\wwwroot\static"
copy /Y "templates\index.html" "aspnet\wwwroot\index.html" >nul
xcopy /E /I /Y "static" "aspnet\wwwroot\static" >nul

REM 2. Clean previous publish folder
if exist "monsterasp_package" rd /s /q "monsterasp_package"

REM 3. Publish ASP.NET Core application for .NET 8.0
echo Compiling and publishing ASP.NET Core site...
cd aspnet
dotnet publish -c Release -o "..\monsterasp_package"
cd ..

REM 4. Create ZIP package for MonsterASP.NET File Manager
echo Creating monsterasp_package.zip...
powershell -NoProfile -Command "if (Test-Path 'monsterasp_package.zip') { Remove-Item 'monsterasp_package.zip' -Force }; Compress-Archive -Path 'monsterasp_package\*' -DestinationPath 'monsterasp_package.zip' -Force"

echo.
echo ===================================================================
echo [SUCCESS] Package created: monsterasp_package.zip
echo.
echo HOW TO DEPLOY TO MONSTERASP.NET:
echo 1. Open MonsterASP.NET Control Panel: https://panel.monsterasp.net/
echo 2. Go to Websites, click your website, then open File Manager
echo 3. Navigate inside the 'wwwroot' folder
echo 4. Upload 'monsterasp_package.zip' directly
echo 5. Click the ZIP file, select 'Extract'
echo 6. Delete the zip file, then open your site in your browser!
echo ===================================================================
endlocal
