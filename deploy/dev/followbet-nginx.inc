# Include in a dedicated dev agent server; templates and login stay on sim.
# Install the Go migration and configure the local template key first.
location ~ "^/(?:\(S\([^)]+\)\)/)?FollowBet/(?:GetFollowBetList|GetFollowBetDetail|GetFollowBetLog|AddFollowBetSetting|UpdateFollowBetSetting|ChangeStatus|DeleteFollowBetSetting)/?$" {
    rewrite "^/\(S\([^)]+\)\)(/.*)$" $1 break;
    proxy_set_header Host $http_host;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_pass http://127.0.0.1:19100;
}
