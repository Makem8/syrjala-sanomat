--[[
Syrjälä Sanomat — KOReader Auto-Refresh Plugin for Jailbroken Kindle (kindlehf)

Drop `morningpaper.koplugin` into `/Volumes/Kindle/koreader/plugins/`.
Set BASE_URL below (or in `/mnt/us/Newspaper/url.txt`) to your GitHub Pages URL:
  e.g. https://<your-github-username>.github.io/syrjala-sanomat
]]--

local DataStorage = require("datastorage")
local InfoMessage = require("ui/widget/infomessage")
local LuaSettings = require("luasettings")
local NetworkMgr = require("ui/network/manager")
local UIManager = require("ui/uimanager")
local WidgetContainer = require("ui/widget/container/widgetcontainer")
local lfs = require("libs/libkoreader-lfs")
local logger = require("logger")
local _ = require("gettext")

local DEFAULT_BASE_URL = "https://YOUR_GITHUB_USERNAME.github.io/syrjala-sanomat"
local PAPER_DIR = "/mnt/us/Newspaper"
local EPUB_PATH = PAPER_DIR .. "/today.epub"
local COVER_PATH = PAPER_DIR .. "/cover.png"
local SDR_PATH = PAPER_DIR .. "/today.sdr"
local SCREENSAVER_DIR = "/mnt/us/koreader/screensaver"

local MorningPaper = WidgetContainer:extend{
    name = "morningpaper",
    is_doc_only = false,
}

function MorningPaper:init()
    self.settings_file = DataStorage:getSettingsDir() .. "/morningpaper.lua"
    self.settings = LuaSettings:open(self.settings_file)
    if self.settings:readSetting("auto_morning_fetch") == nil then
        self.settings:saveSetting("auto_morning_fetch", true)
        self.settings:flush()
    end
    lfs.mkdir(PAPER_DIR)
    lfs.mkdir(SCREENSAVER_DIR)
    self.ui.menu:registerToMainMenu(self)

    -- Also check on KOReader startup if it's morning and today's issue isn't fetched yet
    UIManager:scheduleIn(2, function()
        self:maybeAutoFetch()
    end)
end

function MorningPaper:getBaseUrl()
    -- Allow overriding URL via simple plain-text /mnt/us/Newspaper/url.txt over USB
    local f = io.open(PAPER_DIR .. "/url.txt", "r")
    if f then
        local line = f:read("*l")
        f:close()
        if line and #line > 8 then
            return (line:gsub("/+$", ""))
        end
    end
    return (self.settings:readSetting("base_url") or DEFAULT_BASE_URL):gsub("/+$", "")
end

function MorningPaper:shouldFetchToday()
    local hour = tonumber(os.date("%H")) or 0
    if hour < 6 then
        return false
    end
    local today = os.date("%Y-%m-%d")
    local last = self.settings:readSetting("last_fetched_date")
    return last ~= today
end

function MorningPaper:maybeAutoFetch()
    if not self.settings:isTrue("auto_morning_fetch") then
        return
    end
    if self:shouldFetchToday() then
        self:fetchAndOpen(true)
    end
end

-- Triggered automatically by KOReader whenever you open the magnetic Kindle cover!
function MorningPaper:onResume()
    UIManager:scheduleIn(1, function()
        self:maybeAutoFetch()
    end)
end

function MorningPaper:fetchAndOpen(silent)
    local base_url = self:getBaseUrl()
    if base_url:find("YOUR_GITHUB_USERNAME", 1, true) then
        if not silent then
            UIManager:show(InfoMessage:new{
                text = _("Set your newspaper URL in /mnt/us/Newspaper/url.txt first."),
                timeout = 5,
            })
        end
        return
    end

    NetworkMgr:runWhenConnected(function()
        if not silent then
            UIManager:show(InfoMessage:new{
                text = _("Fetching today's Syrjälä Sanomat..."),
                timeout = 2,
            })
        end

        local tmp_epub = EPUB_PATH .. ".tmp"
        local tmp_cover = COVER_PATH .. ".tmp"
        local epub_cmd = string.format(
            "curl -fsSL --max-time 40 -o '%s' '%s/today.epub'",
            tmp_epub,
            base_url
        )
        local cover_cmd = string.format(
            "curl -fsSL --max-time 25 -o '%s' '%s/cover.png'",
            tmp_cover,
            base_url
        )

        local ok = os.execute(epub_cmd)
        if ok == 0 or ok == true then
            -- Remove old KOReader .sdr state so the new paper always opens on Page 1 (Front Page)
            -- and refreshes its embedded lock-screen book cover!
            os.execute(string.format("rm -rf '%s'", SDR_PATH))
            os.rename(tmp_epub, EPUB_PATH)

            -- Clean up any legacy dated epubs in /mnt/us/Newspaper so zero clutter accumulates
            os.execute(string.format("find '%s' -name 'edition_*.epub' -delete 2>/dev/null", PAPER_DIR))

            local cov_ok = os.execute(cover_cmd)
            if cov_ok == 0 or cov_ok == true then
                os.rename(tmp_cover, COVER_PATH)
                os.execute(string.format("cp -f '%s' '%s/cover.png'", COVER_PATH, SCREENSAVER_DIR))
            end

            self.settings:saveSetting("last_fetched_date", os.date("%Y-%m-%d"))
            self.settings:flush()

            logger.info("MorningPaper: Opening fresh today.epub")
            local ReaderUI = require("apps/reader/readerui")
            ReaderUI:showReader(EPUB_PATH)
        else
            os.remove(tmp_epub)
            if not silent then
                UIManager:show(InfoMessage:new{
                    text = _("Could not download today's edition. Check Wi-Fi or url.txt."),
                    timeout = 4,
                })
            end
        end
    end)
end

function MorningPaper:openCurrentEdition()
    local attr = lfs.attributes(EPUB_PATH)
    if attr then
        local ReaderUI = require("apps/reader/readerui")
        ReaderUI:showReader(EPUB_PATH)
    else
        self:fetchAndOpen(false)
    end
end

function MorningPaper:addToMainMenu(menu_items)
    menu_items.morningpaper = {
        text = _("Syrjälä Sanomat"),
        sorting_hint = "tools",
        sub_item_table = {
            {
                text = _("Open Today's Paper"),
                callback = function()
                    self:openCurrentEdition()
                end,
            },
            {
                text = _("Refresh Today's Edition Now"),
                callback = function()
                    self:fetchAndOpen(false)
                end,
            },
            {
                text = _("Auto-refresh every morning after 06:00"),
                checked_func = function()
                    return self.settings:isTrue("auto_morning_fetch")
                end,
                callback = function()
                    local cur = self.settings:isTrue("auto_morning_fetch")
                    self.settings:saveSetting("auto_morning_fetch", not cur)
                    self.settings:flush()
                end,
            },
        },
    }
end

return MorningPaper
