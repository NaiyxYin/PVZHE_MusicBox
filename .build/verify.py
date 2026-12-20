import json, pathlib, re, zipfile, hashlib, sys

proj = pathlib.Path(__file__).resolve().parents[1]
manifest = json.loads((proj / "mod.json").read_text(encoding="utf-8"))
pkg = proj / "dist" / (manifest["id"] + "-" + manifest["version"] + ".pmod")
out = []
checks = {}


def check(name, value):
    checks[name] = bool(value)
    out.append("%s: %s" % (name, bool(value)))

with zipfile.ZipFile(pkg) as z:
    bad = z.testzip()
    names = z.namelist()
    man_raw = z.read("mod.json")
    man = json.loads(man_raw.decode("utf-8"))
    dll = z.read("Runtime/ModAssembly.dll")

body = (proj / "changelog.txt").read_text(encoding="utf-8")
lines = body.split("\n")
lines[0] = ""
body = "\n".join(l.rstrip() for l in lines).strip()

changelog_item = next(s for s in man["settings"] if s["key"] == "aboutChangelog")
seed = changelog_item["text"] if "text" in changelog_item else changelog_item.get("content", "")

block_121 = body.split("v1.2.1")[1].split("v1.2.0")[0]
block_120 = body.split("v1.2.0")[1].split("v1.1.0")[0]
old_name = "CF音乐".encode("utf-8")
check("ZIP_OK", (bad is None))
out.append("NAMES: %s" % ", ".join(names))
out.append("SIZE_PKG: %d  DLL: %d" % (pkg.stat().st_size, len(dll)))
out.append("VERSION: %s" % man["version"])
out.append("SETTINGS: %d" % len(man["settings"]))
check("DLL_HAS_PREFLIGHT", (b"DescribeAudioRejection" in dll and b"DescribeFlacRejection" in dll
                                      and b"_blockedSlots" in dll and b"UnscannedAudioExtensions" in dll))
check("DLL_HAS_RESUME", (b"OnResumeFrame" in dll and b"ResumeMusicKeys" in dll))
check("DLL_HAS_MENU_PLAYER", all(name in dll for name in (b"MenuPlayer", b"InitializeMenuPlayer", b"SavePlayerLayout", b"OwnsPlayback")))
check("TRIM_SAFE_DRAG_CATCH", b"EntryPointNotFoundException" not in dll and b"DllNotFoundException" not in dll)
check("COMPACT_PAUSE_CONTROL", b"miniToggle" in dll)
check("SCOPED_SCENE_DRAG_INPUT", all(name in dll for name in (b"InstallPointerIsolation", b"CaptureSceneDragging", b"ReleaseInputShield")) and "Scripts/MusicBoxPlayerInput.cs" in man["scripts"])
check("SCENE_RECOVERY", all(name in dll for name in (b"TransitionReady", b"RecoverAudioBinding", b"RestoreBookmark")) and "Scripts/MusicBoxPlayerRecovery.cs" in man["scripts"])
check("NO_FALSE_TAKEOVER_MESSAGE", "播放器已被其他功能接管".encode("utf-16le") not in dll)
check("TOPMOST_SETTING", any(s.get("key") == "playerAlwaysOnTop" and s.get("type") == "bool" and s.get("default") is False and s.get("applyMode") == "immediate" for s in man["settings"]))
check("TOPMOST_RUNTIME", b"PlayerAlwaysOnTop" in dll)
check("PLAYBACK_ORDER_CONTROL", all(name in dll for name in (b"orderSelector", b"PlaylistFinished", b"PlaylistNext", b"AttachPlaylist")) and b"ResetPosition" not in dll)
check("PLAYBACK_ORDER_SETTING", any(s.get("key") == "playbackOrder" and [o["value"] for o in s.get("options", [])] == ["sequence", "reverse", "shuffle", "loop"] for s in man["settings"]))
check("PLAYER_WITHOUT_TOOLTIPS", b"TooltipText" not in dll)
check("NONCOMBAT_CONTEXT_ROUTING", all(name in dll for name in (b"CurrentPlayerContext", b"EnsurePlayerMounted", b"OwnedKey")) and "Scripts/MusicBoxPlayerScenes.cs" in man["scripts"])
check("EDITOR_AND_SETTLEMENT_SETTINGS", all(any(s.get("key") == key and s.get("type") == "enum" and s.get("default") == "off" for s in man["settings"]) for key in ("menuLevelEditorStage", "menuAwardSettlement")))
check("MODAL_AUDIO_LIFETIME", all(name in dll for name in (b"CanInteract", b"RestoreProcessMode")))
check("TRIM_SAFE_TRACK_LOOKUP", b"FindTrackIndex" in dll and b"FindIndex" not in dll)
check("PLAYER_PERSISTS_NATIVE_SETTINGS", all(name in dll for name in (b"TrySaveMenuTrack", b"OpenEditor", b"TrySave", b"ConfiguredMenuTrack")) and "Scripts/MusicBoxPlayerSettings.cs" in man["scripts"])
check("UNIFIED_PLAYER_UI", all(name in dll for name in (b"PlayerDragGesture", b"NativeDragTolerance", b"SetExpanded", b"RefreshVisibility")) and b"PlacePanel" not in dll)
check("PLAYER_VISIBILITY_CONFIG", any(s.get("key") == "showMenuPlayer" and s.get("type") == "bool" and s.get("default") is True and s.get("applyMode") == "immediate" for s in man["settings"]))
check("PLAYER_ASSETS_PACKAGED", "Assets/ui-layout.json" in names and "Scripts/MusicBoxPlayer.cs" in man["scripts"])
check("DLL_HAS_SNIFF", (b"DetectAudioExtension" in dll and b"ReadFileHead" in dll and b"Matches" in dll))
out.append("ID: %s  NAME: %s" % (man["id"], man["name"]))
out.append("SCRIPTS: %s  ENTRY: %s" % (",".join(man["scripts"]), man["runtimeEntryType"]))
check("NO_OLD_NAME", (old_name not in man_raw and old_name not in body.encode("utf-8")))
check("DLL_IS_NEW_TYPE", (b"MusicBoxMod" in dll and b"CFMusic" not in dll))
# 版本检查由宿主按 postId 完成。检查最终包，防止旧 DLL 或旧清单混入。
check("NO_UPDATE_CHANNEL", not any(s["key"] in ("updateChannel", "enableUpdateCheck") for s in man["settings"]))
check("NO_UPDATE_SCRIPT", "Scripts/MusicBoxUpdate.cs" not in man["scripts"])
check("NO_UPDATE_CAPABILITIES", not set(man.get("requiredCapabilities", [])) &
      {"update-notifications-v1", "update-check-status-v1"})
check("NO_SELF_UPDATER", not any(marker in dll for marker in (
    b"NativeHttpRequest", b"StartUpdateCheck", b"UpdateFeedHeaders", b"DesiredPostId",
    b"ReportAvailableAsync", b"ReportUpToDateAsync", "api.github.com".encode("utf-16le"))))
# 重打包只能调单参 CreateEntry：带 CompressionLevel 的重载在游戏裁剪过的运行时里不存在（实机 Method not found），
# 宿主自己写包也只用单参。DLL 元数据里再出现这个名字，就说明那处调用被改回去了。
check("DLL_AVOIDS_COMPRESSION_LEVEL", (b"CompressionLevel" not in dll))
# 旧名只允许出现在一处：编译器写进 DLL/PDB 的 pdb 路径（构建时的工作区目录）。
# 这里为 True 就说明包体里混进了玩家可见的旧名文本，或者构建还是在旧目录里跑的——重跑一次打包即可。
# 构建路径只是诊断信息，新目录编译不含旧名字也是正常情况。
out.append("DLL_HAS_LEGACY_PATH_HINT: %s" % (old_name in dll))
check("PI_HAS_FORMAT_HINT", ("16-bit 立体声" in man.get("playInstructions", "")))

out.append("KEYS: %s" % ",".join(s["key"] for s in man["settings"]))
check("SEED_MATCHES_BODY", (seed == body))

# 版本号：mod.json 的 version 是唯一来源，严格 semver（主.次.补丁，内测可带 -alpha.1 / -beta.1 / -rc.1）。
# 构建号已经取消：「关于」页那句只写 `v<版本>`，包名也只带版本，两处对不上就是没跟着 version 改。
SEMVER = re.compile(r"^(0|[1-9]\d*)\.(0|[1-9]\d*)\.(0|[1-9]\d*)"
                    r"(-[0-9A-Za-z-]+(\.[0-9A-Za-z-]+)*)?"
                    r"(\+[0-9A-Za-z-]+(\.[0-9A-Za-z-]+)*)?$")
version = str(man["version"])
check("VERSION_IS_SEMVER", bool(SEMVER.match(version)))
check("VERSION_HAS_NO_BUILD", ("+" not in version))
about_item = next(s for s in man["settings"] if s["key"] == "aboutAuthor")
about_line = about_item.get("content") or about_item.get("text") or ""
about_match = re.search(r"v\d+\.\d+\.\d+(?:-[0-9A-Za-z.-]+)?(?: \+\d+)?", about_line)
out.append("ABOUT_VERSION: %s  (mod %s)" % (about_match.group(0) if about_match else "缺失 v<版本>", version))
check("ABOUT_VERSION_MATCHES", (about_match is not None and about_match.group(0) == "v" + version))
pkg_stem = "%s-%s" % (re.sub(r"[^0-9A-Za-z._-]", "_", man["id"]), version)
check("PKG_NAME_MATCHES", (pkg.name == pkg_stem + ".pmod"))
check("PKG_NAME_HAS_NO_HASH", (re.search(r"-[0-9A-F]{8}(?=\.pmod$)", pkg.name) is None))

# 官网统一更新（游戏 2026-10-15 接入）：`postId` 填官网对应 Mod 投稿的数字 ID，和本地 `id` 无关，
# 宿主启动后自己 POST api.pvzhe.com/check_update_mods，模组一行联网代码都不用写。
# 它必须是不含前导零的正整数文本（XWModManifest.IsValidPostId），写成 "02" 或带空格就静默不参加检查。
post_id = str(man.get("postId") or "")
out.append("POST_ID: %s" % (post_id or "未绑定"))
check("POST_ID_IS_WEBSITE_ID", bool(re.match(r"^[1-9][0-9]*$", post_id)))

# 宿主 2026-10-14 起先校验原始元数据，非法包直接拒载（只留一条诊断预览），所以这几条按宿主的规则自查一遍：
# id 非空且 ≤32、只允许 0-9A-Za-z_.-、不能数字开头；author 必填且 ≤32；version ≤32 且是严格 semver。
mod_id = str(man["id"]); mod_author = str(man.get("author") or "")
check("METADATA_HOST_VALID", (
    0 < len(mod_id) <= 32 and re.match(r"^(?![0-9])[0-9A-Za-z_.-]+$", mod_id) is not None
    and 0 < len(mod_author) <= 32
    and 0 < len(version) <= 32 and bool(SEMVER.match(version))))

check("OFFICIAL_POST_ID", man.get("postId") == "2")
check("OFFICIAL_LINKS_ONLY", all(
    re.fullmatch(r"https://www\.pvzhe\.com/mods/[1-9][0-9]*", url)
    for item in man["settings"]
    for url in re.findall(r"\[url=([^\]]*)\]", item.get("content", ""), re.I)))

out.append("PLAY_INSTRUCTIONS_LEN: %d" % len(man.get("playInstructions", "")))
out.append("RESUME_LINE_IN_121_BLOCK: %s" % ("修复：从载入界面" in block_121))
out.append("SNIFF_LINE_IN_121_BLOCK: %s" % ("文件名和歌曲实际格式" in block_121))
out.append("RESUME_LINE_IN_120_BLOCK: %s" % ("修复：从载入界面" in block_120))
out.append("SHA16: %s" % hashlib.sha256(pkg.read_bytes()).hexdigest()[:16])
(proj / ".build/TEMP/verify.txt").write_text("\n".join(out), encoding="utf-8")
failures = [name for name, passed in checks.items() if not passed]
if failures:
    print("FAIL: " + ", ".join(failures))
    sys.exit(1)
print("PASS: %d package checks" % len(checks))
