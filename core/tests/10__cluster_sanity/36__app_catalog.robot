*** Settings ***
Library     SSHLibrary
Resource    api.resource


*** Test Cases ***
Set app catalog rejects non-HTTPS URL
    Run task    cluster/set-app-catalog    {"enabled": true, "url": "http://insecure.example/catalog.json"}    decode_json=${FALSE}    rc_expected=2

Disable app catalog makes list-catalog return empty without error
    ${updated} =    Run task    cluster/set-app-catalog    {"enabled": false}
    Should Be Equal    ${updated['enabled']}    ${FALSE}
    ${catalog} =    Run task    cluster/list-catalog    null
    Should Be Equal    ${catalog['enabled']}    ${FALSE}
    Should Be Empty    ${catalog['forges']}
    Should Be Empty    ${catalog['apps']}
    Should Be Empty    ${catalog['fetch_error']}

Reset app catalog URL and re-enable
    ${updated} =    Run task    cluster/set-app-catalog    {"enabled": true, "url": ""}
    Should Be Equal    ${updated['enabled']}    ${TRUE}
    Should Be Equal    ${updated['url']}    ${updated['default_url']}

Clean repositories cache also clears catalog cache
    ${output}    ${error}    ${rc} =    Execute Command    redis-cli HSET cluster/catalog_cache url "https://example.org/catalog.json" data "{}"    return_stderr=${True}    return_rc=${True}
    Should Be Equal As Integers    ${rc}    0
    Run task    cluster/clean-repositories-cache    null    decode_json=${FALSE}
    ${exists}    ${error}    ${rc} =    Execute Command    redis-cli EXISTS cluster/catalog_cache    return_stderr=${True}    return_rc=${True}
    Should Be Equal As Integers    ${rc}    0
    Should Be Equal As Strings    ${exists.strip()}    0
