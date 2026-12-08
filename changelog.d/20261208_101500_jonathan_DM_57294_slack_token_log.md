### Bug fixes

- Unfurlbot no longer writes its Slack bot token to its log. When Slack rejected a `chat.postMessage` request (a response with `ok` set to false), the "Failed to send Slack message" error log recorded the token as its `reply_message` field. That field now holds the message that was posted, as intended. The token is also no longer added to the JSON body of the request, where Slack does not accept it. It is sent only in the `Authorization` header.
