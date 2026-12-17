*** Settings ***
Library     SSHLibrary
Resource    api.resource

*** Test Cases ***
Get the cluster backup URL
    ${response} =    Run task    cluster/download-cluster-backup    {"password":"0000"}
    Should End With    ${response}[path]    dump.json.gz.gpg
    ${stdout}  ${stderr}  ${rc} =  Execute Command    curl -f --head http://127.0.0.1:9311/backup/${response}[path]    return_stderr=${TRUE}    return_rc=${TRUE}
    Should Be Equal As Integers    ${rc}    0
    Set Suite Variable    ${BACKUP_URL}    http://127.0.0.1:9311/backup/${response}[path]

Retrieve the cluster backup
    ${response} =    Run task    cluster/retrieve-cluster-backup
    ...    {"type":"url","url":"${BACKUP_URL}","tls_verify":false,"password":"0000"}
    Should Be True    ${response}[single_node_cluster]

Retrieve the cluster backup with a wrong password
    Run task    cluster/retrieve-cluster-backup
    ...    {"type":"url","url":"${BACKUP_URL}","tls_verify":false,"password":"wrong"}
    ...    decode_json=${FALSE}    rc_expected=2
