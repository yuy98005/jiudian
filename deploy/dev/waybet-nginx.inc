# Include in the dev member server (18690) after migrating its Go database.
# Route the entire API as one unit; templates and scripts still come from sim.
location ~* "^/(?:\(S\([^)]+\)\)/)?WayBet/(?:AllList|List|Detail|(?:Get(?:Position|Double|Dragon|Draw|Track)Detail)|(?:Create|Update)(?:Position|Double|Dragon|Draw|Track)|SuspendOrRun|SwitchRunStatus|Delete)/?$" {
    rewrite "^/\(S\([^)]+\)\)(/.*)$" $1 break;
    proxy_set_header Host $http_host;
    proxy_set_header X-Real-IP "";
    proxy_set_header X-Forwarded-For "";
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header X-Game-Id "";
    proxy_pass http://daxin_dev_go;
}
