[![tests](https://github.com/boutetnico/ansible-role-cloudflare-one/workflows/Test%20ansible%20role/badge.svg)](https://github.com/boutetnico/ansible-role-cloudflare-one/actions?query=workflow%3A%22Test+ansible+role%22)
[![Ansible Galaxy](https://img.shields.io/badge/galaxy-boutetnico.cloudflare_one-blue.svg)](https://galaxy.ansible.com/boutetnico/cloudflare_one)

ansible-role-cloudflare-one
===========================

This role manages a [Cloudflare One](https://developers.cloudflare.com/cloudflare-one/) (Zero Trust) account through the API: team name, Gateway logging, device enrollment by [One-time PIN](https://developers.cloudflare.com/cloudflare-one/integrations/identity-providers/one-time-pin/) for a list of emails, device settings such as the Gateway proxy, the [Split Tunnels](https://developers.cloudflare.com/cloudflare-one/team-and-resources/devices/cloudflare-one-client/configure/route-traffic/split-tunnels/) include list of the default device profile, and a remotely-managed tunnel with its [hostname routes](https://developers.cloudflare.com/cloudflare-one/networks/connectors/cloudflare-tunnel/private-net/cloudflared/connect-private-hostname/). A setting is written only when it differs from the account. Routes of the tunnel missing from `cloudflare_one_hostname_routes` are removed.

`tasks_from: inventory` prints one line per setting and changes nothing. Both support check mode.

Requirements
------------

Ansible 2.15 or newer.

An [account API token](https://developers.cloudflare.com/fundamentals/api/get-started/account-owned-tokens/) with these permissions: Zero Trust, Access: Apps, Access: Policies, Cloudflare One Connector: cloudflared, Cloudflare One Networks (all Edit).

Supported Platforms
-------------------

The role only calls the API, so it runs anywhere Ansible does, usually on `localhost`.

Role Variables
--------------

| Variable                              | Required | Default                          | Choices | Comments                                                                        |
|---------------------------------------|----------|----------------------------------|---------|---------------------------------------------------------------------------------|
| cloudflare_one_account_id             | true     |                                  | string  | Account ID.                                                                     |
| cloudflare_one_api_token              | true     |                                  | string  | Account API token. Keep it in Ansible Vault.                                    |
| cloudflare_one_team                   | true     |                                  | string  | Team name, the `<team>.cloudflareaccess.com` users type when they enroll.       |
| cloudflare_one_organization_name      | true     | `cloudflare_one_team`            | string  | Organization name shown on the login page.                                      |
| cloudflare_one_enrollment_emails      | true     | `[]`                             | list    | Emails allowed to enroll a device.                                              |
| cloudflare_one_enrollment_policy_name | true     | `Team members`                   | string  | Name of the reusable Access policy holding the emails.                          |
| cloudflare_one_logging                | true     | all logging off, PII redacted    | dict    | Body of `PUT /gateway/logging`. See `defaults/main.yml`.                        |
| cloudflare_one_device_settings        | true     | Gateway proxy on                 | dict    | Fields of `PATCH /devices/settings`. The proxy is required by hostname routes.  |
| cloudflare_one_split_tunnel_include   | true     | hostname routes and team domain  | list    | Include list of the default device profile. See `defaults/main.yml`.            |
| cloudflare_one_tunnel_name            | false    |                                  | string  | Name of the remotely-managed tunnel. Empty skips the tunnel and its routes.     |
| cloudflare_one_hostname_routes        | false    | `[]`                             | list    | Lowercase hostnames routed through the tunnel: `hostname`, optional `comment`.  |
| cloudflare_one_show_tunnel_token      | false    | `false`                          | bool    | Print the token cloudflared needs to run the tunnel.                            |
| cloudflare_one_api                    | true     | `https://api.cloudflare.com/...` | string  | API base URL of the account.                                                    |
| cloudflare_one_inventory_endpoints    | true     |                                  | list    | Endpoints read by `tasks_from: inventory`. See `defaults/main.yml`.             |

Dependencies
------------

None

Example Playbook
----------------

    - hosts: localhost
      connection: local
      gather_facts: false
      roles:
        - role: ansible-role-cloudflare-one
          cloudflare_one_account_id: 0123456789abcdef0123456789abcdef
          cloudflare_one_api_token: "{{ vault_cloudflare_one_api_token }}"
          cloudflare_one_team: example
          cloudflare_one_enrollment_emails:
            - alice@example.com

Testing
-------

    molecule test

The tests run the role against a local stand-in for the Cloudflare API, `molecule/default/files/cloudflare_api_mock.py`.

License
-------

MIT

Author Information
------------------

[@boutetnico](https://github.com/boutetnico)
