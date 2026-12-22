; Inno Setup script for Igris. Compile with scripts\install\build_installer.ps1
#ifndef MyAppVersion
  #define MyAppVersion "1.0.5"
#endif
#define MyAppName "Igris"
#define MyAppPublisher "Igris"
#define MyAppExeName "Igris.exe"

[Setup]
AppId={{8A3E0D2C-7B44-4A9E-9F39-6A1C5C4B7D10}
AppName={#MyAppName}
AppVersion={#MyAppVersion}
AppPublisher={#MyAppPublisher}
DefaultDirName={localappdata}\Programs\Igris
DefaultGroupName=Igris
PrivilegesRequired=lowest
SetupIconFile=..\..\assets\igris-logo.ico
; Inno Setup 6.7.0-6.7.3 leaks RedirectionGuard into [Run] children (blocks uv's
; Python junctions with os error 448). Safe to remove once building on 6.7.4+.
RedirectionGuard=no
OutputDir=..\..\dist
OutputBaseFilename=IgrisSetup
Compression=lzma2
SolidCompression=yes
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
WizardStyle=modern

[Files]
Source: "..\..\*"; DestDir: "{app}"; Excludes: ".venv,frontend\node_modules,.git,__pycache__,.streamlit,.pytest_cache,*.pyc,dist,rust\target,desktop\src-tauri\binaries\ollama-aarch64-apple-darwin"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "..\..\scripts\install\Install-Igris.ps1"; DestDir: "{app}\scripts\install"; Flags: ignoreversion

[InstallDelete]
; Clear source/docs folders before copying so files removed between versions do not
; linger after an in-place upgrade. Keeps .venv and frontend\node_modules intact.
Type: filesandordirs; Name: "{app}\.github"
Type: filesandordirs; Name: "{app}\assets"
Type: filesandordirs; Name: "{app}\configs"
Type: filesandordirs; Name: "{app}\deploy"
Type: filesandordirs; Name: "{app}\desktop"
Type: filesandordirs; Name: "{app}\docs"
Type: filesandordirs; Name: "{app}\examples"
Type: filesandordirs; Name: "{app}\scripts"
Type: filesandordirs; Name: "{app}\src"
Type: filesandordirs; Name: "{app}\tests"
Type: filesandordirs; Name: "{app}\frontend\src"
Type: filesandordirs; Name: "{app}\frontend\public"

[Icons]
Name: "{group}\Igris"; Filename: "{app}\.venv\Scripts\pythonw.exe"; IconFilename: "{app}\assets\igris-logo.ico"; Parameters: "-m igris.igris_desktop"; WorkingDir: "{app}"
Name: "{userdesktop}\Igris"; Filename: "{app}\.venv\Scripts\pythonw.exe"; IconFilename: "{app}\assets\igris-logo.ico"; Parameters: "-m igris.igris_desktop"; WorkingDir: "{app}"; Tasks: desktopicon

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; GroupDescription: "Shortcuts:"
Name: "autostart"; Description: "Start Igris when Windows starts"; GroupDescription: "Startup:"

[Registry]
Root: HKCU; Subkey: "Software\Microsoft\Windows\CurrentVersion\Run"; ValueType: string; ValueName: "Igris"; ValueData: """{app}\.venv\Scripts\pythonw.exe"" -m igris.igris_desktop"; Flags: uninsdeletevalue; Tasks: autostart

[Run]
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\scripts\install\Install-Igris.ps1"" -SourceDir ""{app}"" -InstallDir ""{app}"" -NoLaunch -AppVersion ""{#MyAppVersion}"" -SetupConfigFile ""{tmp}\igris-brain-setup.txt"" -VoiceConfigFile ""{tmp}\igris-voice-setup.txt"""; StatusMsg: "Finishing Igris setup (Python env, HUD, AI brains - Ollama download can take a few minutes)..."; Flags: waituntilterminated runhidden
Filename: "{app}\.venv\Scripts\pythonw.exe"; Parameters: "-m igris.igris_desktop --open"; WorkingDir: "{app}"; Description: "Launch Igris"; Flags: postinstall nowait skipifsilent; Check: CanLaunchIgris

[Code]
var
  BrainPage: TInputOptionWizardPage;
  OllamaPage: TInputQueryWizardPage;
  OpenCodePage: TInputQueryWizardPage;
  GroqPage: TInputQueryWizardPage;
  MistralPage: TInputQueryWizardPage;
  XaiPage: TInputQueryWizardPage;
  MoonshotPage: TInputQueryWizardPage;
  MinimaxPage: TInputQueryWizardPage;
  AtlasCloudPage: TInputQueryWizardPage;
  GeminiPage: TInputQueryWizardPage;
  OpenAIPage: TInputQueryWizardPage;
  ClaudePage: TInputQueryWizardPage;
  GlmPage: TInputQueryWizardPage;
  DeepSeekPage: TInputQueryWizardPage;
  OpenRouterPage: TInputQueryWizardPage;
  NvidiaPage: TInputQueryWizardPage;
  CustomPage: TInputQueryWizardPage;
  VoicePage: TInputOptionWizardPage;

function MakeKeyPage(AfterID: Integer; ProviderLabel, DefaultModel: String; IncludeBase: Boolean): TInputQueryWizardPage;
begin
  Result := CreateInputQueryPage(AfterID, ProviderLabel, 'Sign in to ' + ProviderLabel,
    'Your API key is stored only on this PC in ~/.igris/cloud-keys.env. Leave Model blank for the default.');
  Result.Add('API key:', True);
  Result.Add('Model (optional):', False);
  if IncludeBase then
    Result.Add('Base URL (required):', False);
  Result.Values[1] := DefaultModel;
end;

procedure InitializeWizard;
begin
  BrainPage := CreateInputOptionPage(wpSelectTasks,
    'AI Brains', 'Which AI providers should Igris set up?',
    'Tick any you want to sign in to now. You can add or change keys later in the app under Settings > AI Models.',
    False, True);
  BrainPage.Add('Local Ollama - free and private (downloads Ollama + qwen3.5:2b, about 2 GB)');
  BrainPage.Add('OpenCode Go');
  BrainPage.Add('Groq');
  BrainPage.Add('Mistral');
  BrainPage.Add('xAI (Grok)');
  BrainPage.Add('Moonshot (Kimi)');
  BrainPage.Add('MiniMax');
  BrainPage.Add('Atlas Cloud');
  BrainPage.Add('Gemini');
  BrainPage.Add('OpenAI');
  BrainPage.Add('Claude (Anthropic)');
  BrainPage.Add('GLM (Z.ai)');
  BrainPage.Add('DeepSeek');
  BrainPage.Add('OpenRouter');
  BrainPage.Add('NVIDIA');
  BrainPage.Add('Custom OpenAI-compatible endpoint');
  BrainPage.Values[0] := True;

  OllamaPage := CreateInputQueryPage(BrainPage.ID,
    'Local Ollama', 'Choose your local model',
    'Igris downloads Ollama if needed, starts it, and pulls this model. Leave blank for qwen3.5:2b.');
  OllamaPage.Add('Local model (optional):', False);

  OpenCodePage := MakeKeyPage(OllamaPage.ID, 'OpenCode Go', 'deepseek-v4.1-flash', False);
  GroqPage := MakeKeyPage(OpenCodePage.ID, 'Groq', 'openai/gpt-oss-120b', False);
  MistralPage := MakeKeyPage(GroqPage.ID, 'Mistral', 'mistral-small-latest', False);
  XaiPage := MakeKeyPage(MistralPage.ID, 'xAI (Grok)', 'grok-4.7', False);
  MoonshotPage := MakeKeyPage(XaiPage.ID, 'Moonshot (Kimi)', 'kimi-k3.1-pro', False);
  MinimaxPage := MakeKeyPage(MoonshotPage.ID, 'MiniMax', 'MiniMax-M3', False);
  AtlasCloudPage := MakeKeyPage(MinimaxPage.ID, 'Atlas Cloud', 'atlascloud/openai/gpt-5.4-mini', False);
  GeminiPage := MakeKeyPage(AtlasCloudPage.ID, 'Gemini', 'gemini-3.8-flash', False);
  OpenAIPage := MakeKeyPage(GeminiPage.ID, 'OpenAI', 'gpt-6-luna', False);
  ClaudePage := MakeKeyPage(OpenAIPage.ID, 'Claude (Anthropic)', 'claude-haiku-5-5', False);
  GlmPage := MakeKeyPage(ClaudePage.ID, 'GLM (Z.ai)', 'glm-5.3-flash', False);
  DeepSeekPage := MakeKeyPage(GlmPage.ID, 'DeepSeek', 'deepseek-chat', False);
  OpenRouterPage := MakeKeyPage(DeepSeekPage.ID, 'OpenRouter', 'nvidia/nemotron-3.5-lightning:free', False);
  NvidiaPage := MakeKeyPage(OpenRouterPage.ID, 'NVIDIA', 'nvidia/nemotron-3.5-lightning-30b-a3b', False);
  CustomPage := MakeKeyPage(NvidiaPage.ID, 'Custom (OpenAI-compatible)', '', True);

  VoicePage := CreateInputOptionPage(CustomPage.ID,
    'Voices', 'Which voice packs should Igris set up?',
    'Recommended voices are ticked. You can enable or download more voices later in Settings > Voice. Edge voices stream online; Kokoro local voices are downloaded during setup.',
    False, True);
  VoicePage.Add('English - recommended: Heart, Bella, Nicole, Emma, George (Kokoro local) + Christopher, Andrew, Oliver, Ava, Hollie (Edge online)');
  VoicePage.Add('English - extra voices: 15 more Kokoro + Edge voices (weaker or additional accents)');
  VoicePage.Add('French - Siwis (Kokoro local) + Yves, Yvette (Edge online)');
  VoicePage.Add('Spanish - Dora, Alex, Santa (Kokoro local) + Alvaro, Elvira, Ximena (Edge online)');
  VoicePage.Add('Italian - Sara, Nicola (Kokoro local) + Diego, Isabella (Edge online)');
  VoicePage.Add('German - Christoph, Tanja (Edge online; Kokoro has no German voices)');
  VoicePage.Add('Hindi - Alpha, Omega (Kokoro local)');
  VoicePage.Values[0] := True;
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := False;
  if PageID = OllamaPage.ID then
    Result := not BrainPage.Values[0]
  else if PageID = OpenCodePage.ID then
    Result := not BrainPage.Values[1]
  else if PageID = GroqPage.ID then
    Result := not BrainPage.Values[2]
  else if PageID = MistralPage.ID then
    Result := not BrainPage.Values[3]
  else if PageID = XaiPage.ID then
    Result := not BrainPage.Values[4]
  else if PageID = MoonshotPage.ID then
    Result := not BrainPage.Values[5]
  else if PageID = MinimaxPage.ID then
    Result := not BrainPage.Values[6]
  else if PageID = AtlasCloudPage.ID then
    Result := not BrainPage.Values[7]
  else if PageID = GeminiPage.ID then
    Result := not BrainPage.Values[8]
  else if PageID = OpenAIPage.ID then
    Result := not BrainPage.Values[9]
  else if PageID = ClaudePage.ID then
    Result := not BrainPage.Values[10]
  else if PageID = GlmPage.ID then
    Result := not BrainPage.Values[11]
  else if PageID = DeepSeekPage.ID then
    Result := not BrainPage.Values[12]
  else if PageID = OpenRouterPage.ID then
    Result := not BrainPage.Values[13]
  else if PageID = NvidiaPage.ID then
    Result := not BrainPage.Values[14]
  else if PageID = CustomPage.ID then
    Result := not BrainPage.Values[15];
end;

function ValidateKeyPage(Page: TInputQueryWizardPage; ProviderName: String; NeedBase: Boolean): Boolean;
begin
  Result := True;
  if Trim(Page.Values[0]) = '' then
  begin
    MsgBox('Please enter the ' + ProviderName + ' API key (or untick it on the Brains page).', mbError, MB_OK);
    Result := False;
    Exit;
  end;
  if NeedBase then
  begin
    if Trim(Page.Values[2]) = '' then
    begin
      MsgBox('Please enter the Base URL for the custom provider.', mbError, MB_OK);
      Result := False;
      Exit;
    end;
  end;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
begin
  Result := True;
  if WizardSilent then
    Exit;
  if (CurPageID = OpenCodePage.ID) and not ValidateKeyPage(OpenCodePage, 'OpenCode Go', False) then
  begin Result := False; Exit; end;
  if (CurPageID = GroqPage.ID) and not ValidateKeyPage(GroqPage, 'Groq', False) then
  begin Result := False; Exit; end;
  if (CurPageID = MistralPage.ID) and not ValidateKeyPage(MistralPage, 'Mistral', False) then
  begin Result := False; Exit; end;
  if (CurPageID = XaiPage.ID) and not ValidateKeyPage(XaiPage, 'xAI', False) then
  begin Result := False; Exit; end;
  if (CurPageID = MoonshotPage.ID) and not ValidateKeyPage(MoonshotPage, 'Moonshot', False) then
  begin Result := False; Exit; end;
  if (CurPageID = MinimaxPage.ID) and not ValidateKeyPage(MinimaxPage, 'MiniMax', False) then
  begin Result := False; Exit; end;
  if (CurPageID = AtlasCloudPage.ID) and not ValidateKeyPage(AtlasCloudPage, 'Atlas Cloud', False) then
  begin Result := False; Exit; end;
  if (CurPageID = GeminiPage.ID) and not ValidateKeyPage(GeminiPage, 'Gemini', False) then
  begin Result := False; Exit; end;
  if (CurPageID = OpenAIPage.ID) and not ValidateKeyPage(OpenAIPage, 'OpenAI', False) then
  begin Result := False; Exit; end;
  if (CurPageID = ClaudePage.ID) and not ValidateKeyPage(ClaudePage, 'Claude', False) then
  begin Result := False; Exit; end;
  if (CurPageID = GlmPage.ID) and not ValidateKeyPage(GlmPage, 'GLM', False) then
  begin Result := False; Exit; end;
  if (CurPageID = DeepSeekPage.ID) and not ValidateKeyPage(DeepSeekPage, 'DeepSeek', False) then
  begin Result := False; Exit; end;
  if (CurPageID = OpenRouterPage.ID) and not ValidateKeyPage(OpenRouterPage, 'OpenRouter', False) then
  begin Result := False; Exit; end;
  if (CurPageID = NvidiaPage.ID) and not ValidateKeyPage(NvidiaPage, 'NVIDIA', False) then
  begin Result := False; Exit; end;
  if (CurPageID = CustomPage.ID) and not ValidateKeyPage(CustomPage, 'Custom', True) then
  begin Result := False; Exit; end;
end;

procedure AddProviderPage(Lines: TStringList; Name: String; Page: TInputQueryWizardPage; IncludeBase: Boolean);
begin
  Lines.Add(Name + '.api_key=' + Trim(Page.Values[0]));
  Lines.Add(Name + '.model=' + Trim(Page.Values[1]));
  if IncludeBase then
    Lines.Add(Name + '.base_url=' + Trim(Page.Values[2]));
end;

procedure SaveVoiceConfig;
var
  Lines: TStringList;
begin
  Lines := TStringList.Create;
  try
    if VoicePage.Values[0] then Lines.Add('en-core');
    if VoicePage.Values[1] then Lines.Add('en-extra');
    if VoicePage.Values[2] then Lines.Add('fr');
    if VoicePage.Values[3] then Lines.Add('es');
    if VoicePage.Values[4] then Lines.Add('it');
    if VoicePage.Values[5] then Lines.Add('de');
    if VoicePage.Values[6] then Lines.Add('hi');
    if Lines.Count = 0 then Lines.Add('en-core');
    Lines.SaveToFile(ExpandConstant('{tmp}\igris-voice-setup.txt'));
  finally
    Lines.Free;
  end;
end;

procedure SaveBrainConfig;
var
  Lines: TStringList;
  ActiveSet: Boolean;
  OllamaModel: String;
begin
  Lines := TStringList.Create;
  try
    if WizardSilent then
      Lines.Add('active=skip')
    else
    begin
      ActiveSet := False;
      if BrainPage.Values[0] then
      begin
        OllamaModel := Trim(OllamaPage.Values[0]);
        if OllamaModel = '' then
          OllamaModel := 'qwen3.5:2b';
        Lines.Add('ollama.model=' + OllamaModel);
        Lines.Add('active=ollama');
        ActiveSet := True;
      end;
      if BrainPage.Values[1] then
      begin
        AddProviderPage(Lines, 'opencode', OpenCodePage, False);
        if not ActiveSet then begin Lines.Add('active=opencode'); ActiveSet := True; end;
      end;
      if BrainPage.Values[2] then
      begin
        AddProviderPage(Lines, 'groq', GroqPage, False);
        if not ActiveSet then begin Lines.Add('active=groq'); ActiveSet := True; end;
      end;
      if BrainPage.Values[3] then
      begin
        AddProviderPage(Lines, 'mistral', MistralPage, False);
        if not ActiveSet then begin Lines.Add('active=mistral'); ActiveSet := True; end;
      end;
      if BrainPage.Values[4] then
      begin
        AddProviderPage(Lines, 'xai', XaiPage, False);
        if not ActiveSet then begin Lines.Add('active=xai'); ActiveSet := True; end;
      end;
      if BrainPage.Values[5] then
      begin
        AddProviderPage(Lines, 'moonshot', MoonshotPage, False);
        if not ActiveSet then begin Lines.Add('active=moonshot'); ActiveSet := True; end;
      end;
      if BrainPage.Values[6] then
      begin
        AddProviderPage(Lines, 'minimax', MinimaxPage, False);
        if not ActiveSet then begin Lines.Add('active=minimax'); ActiveSet := True; end;
      end;
      if BrainPage.Values[7] then
      begin
        AddProviderPage(Lines, 'atlascloud', AtlasCloudPage, False);
        if not ActiveSet then begin Lines.Add('active=atlascloud'); ActiveSet := True; end;
      end;
      if BrainPage.Values[8] then
      begin
        AddProviderPage(Lines, 'gemini', GeminiPage, False);
        if not ActiveSet then begin Lines.Add('active=gemini'); ActiveSet := True; end;
      end;
      if BrainPage.Values[9] then
      begin
        AddProviderPage(Lines, 'openai', OpenAIPage, False);
        if not ActiveSet then begin Lines.Add('active=openai'); ActiveSet := True; end;
      end;
      if BrainPage.Values[10] then
      begin
        AddProviderPage(Lines, 'claude', ClaudePage, False);
        if not ActiveSet then begin Lines.Add('active=claude'); ActiveSet := True; end;
      end;
      if BrainPage.Values[11] then
      begin
        AddProviderPage(Lines, 'glm', GlmPage, False);
        if not ActiveSet then begin Lines.Add('active=glm'); ActiveSet := True; end;
      end;
      if BrainPage.Values[12] then
      begin
        AddProviderPage(Lines, 'deepseek', DeepSeekPage, False);
        if not ActiveSet then begin Lines.Add('active=deepseek'); ActiveSet := True; end;
      end;
      if BrainPage.Values[13] then
      begin
        AddProviderPage(Lines, 'openrouter', OpenRouterPage, False);
        if not ActiveSet then begin Lines.Add('active=openrouter'); ActiveSet := True; end;
      end;
      if BrainPage.Values[14] then
      begin
        AddProviderPage(Lines, 'nvidia', NvidiaPage, False);
        if not ActiveSet then begin Lines.Add('active=nvidia'); ActiveSet := True; end;
      end;
      if BrainPage.Values[15] then
      begin
        AddProviderPage(Lines, 'custom', CustomPage, True);
        if not ActiveSet then begin Lines.Add('active=custom'); ActiveSet := True; end;
      end;
      if not ActiveSet then
        Lines.Add('active=skip');
    end;
    Lines.SaveToFile(ExpandConstant('{tmp}\igris-brain-setup.txt'));
  finally
    Lines.Free;
  end;
end;

function CanLaunchIgris: Boolean;
begin
  Result := FileExists(ExpandConstant('{app}\.venv\Scripts\pythonw.exe'));
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssDone then
  begin
    if not WizardSilent and (not FileExists(ExpandConstant('{app}\.venv\Scripts\pythonw.exe'))) then
      MsgBox('Igris setup did not finish correctly. Please check ' +
        ExpandConstant('{userprofile}\.igris\install.log') +
        ' and re-run the installer.', mbError, MB_OK);
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
begin
  SaveBrainConfig;
  SaveVoiceConfig;
  Result := '';
end;
