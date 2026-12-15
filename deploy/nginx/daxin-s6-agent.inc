# Include inside the shared agent server only.
location ~ "^/(?:\(S\([^)]+\)\)/)?FollowBet/(?:GetFollowBetList|GetFollowBetDetail|GetFollowBetLog|AddFollowBetSetting|UpdateFollowBetSetting|ChangeStatus|DeleteFollowBetSetting)/?$" {
    rewrite "^(?:/\(S\([^)]+\)\))?(/FollowBet/[^/]+)/?$" $1 break;
    proxy_pass http://daxin_go_backend;
}
