# Include inside the shared member server only.
location ~* "^/(?:\(S\([^)]+\)\)/)?WayBet/(?:AllList|List|Detail|Get(?:Position|Double|Dragon|Draw|Track)Detail|(?:Create|Update)(?:Position|Double|Dragon|Draw|Track)|SuspendOrRun|SwitchRunStatus|Delete)/?$" {
    rewrite "^/\(S\([^)]+\)\)(/.*)$" $1 break;
    proxy_set_header Host $host;
    proxy_set_header X-Real-IP $remote_addr;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header X-Game-Id $hq_game_id;
    proxy_pass http://daxin_go_backend;
}
