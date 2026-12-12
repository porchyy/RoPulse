local TOKEN = "ใส่รหัสจากหน้าต่างโปรแกรม Windows"
local requestHttp = request or http_request or (syn and syn.request)
assert(type(requestHttp) == "function", "ตัวรันไม่รองรับ HTTP request")
assert(TOKEN ~= "ใส่รหัสจากหน้าต่างโปรแกรม Windows", "กรุณาใส่รหัสจากโปรแกรม Windows")

local players = game:GetService("Players")
local http = game:GetService("HttpService")
local marketplace = game:GetService("MarketplaceService")
local player = players.LocalPlayer
local started = time()

while true do
    local ok, err = pcall(function()
        local elapsed = math.floor(time() - started)
        local mapOk, map = pcall(function()
            return marketplace:GetProductInfo(game.PlaceId).Name
        end)
        local pingOk, ping = pcall(function()
            return player:GetNetworkPing()
        end)
        local response = requestHttp({
            Url = "http://127.0.0.1:8765/status",
            Method = "POST",
            Headers = { ["Content-Type"] = "application/json", Authorization = "Bearer " .. TOKEN },
            Body = http:JSONEncode({
                name = player.Name,
                display_name = player.DisplayName,
                place = mapOk and map or ("Place ID: " .. tostring(game.PlaceId)),
                uptime = string.format("%02d:%02d:%02d", math.floor(elapsed / 3600), math.floor(elapsed % 3600 / 60), elapsed % 60),
                ping = pingOk and string.format("%.0f ms", ping * 1000) or "ไม่พร้อมใช้งาน",
            }),
        })
        local status = response and (response.StatusCode or response.Status)
        if type(status) == "number" and (status < 200 or status >= 300) then
            warn("ส่งข้อมูลให้โปรแกรม Windows ไม่สำเร็จ: HTTP " .. status)
        end
    end)
    if not ok then warn("ส่งข้อมูลให้โปรแกรม Windows ไม่สำเร็จ: " .. tostring(err)) end
    task.wait(15)
end
