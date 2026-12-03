# VPN preshared key Schema

```txt
http://schema.nethserver.org/cluster/add-node-output.json#/properties/vpn_preshared_key
```

WireGuard preshared key of the cluster VPN. Returned only if the input has `vpn_psk` set to true

| Abstract            | Extensible | Status         | Identifiable            | Custom Properties | Additional Properties | Access Restrictions | Defined In                                                                    |
| :------------------ | :--------- | :------------- | :---------------------- | :---------------- | :-------------------- | :------------------ | :---------------------------------------------------------------------------- |
| Can be instantiated | No         | Unknown status | Unknown identifiability | Forbidden         | Allowed               | none                | [add-node-output.json\*](cluster/add-node-output.json "open original schema") |

## vpn_preshared_key Type

`string` ([VPN preshared key](add-node-output-properties-vpn-preshared-key.md))
