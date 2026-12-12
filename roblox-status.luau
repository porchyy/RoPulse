local TOKEN = "INSERT_TOKEN_FROM_WINDOWS_APP"
local requestHttp = request or http_request or (syn and syn.request)
assert(type(requestHttp) == "function", "Executor does not support HTTP requests")
assert(TOKEN ~= "INSERT_TOKEN_FROM_WINDOWS_APP", "Enter the token from the Windows app")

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
                ping = pingOk and string.format("%.0f ms", ping * 1000) or "Unavailable",
            }),
        })
        local status = response and (response.StatusCode or response.Status)
        if type(status) == "number" and (status < 200 or status >= 300) then
            warn("Failed to send data to the Windows app: HTTP " .. status)
        end
    end)
    if not ok then warn("Failed to send data to the Windows app: " .. tostring(err)) end
    task.wait(15)
end
