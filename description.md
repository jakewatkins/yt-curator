# YouTube Playlist curator

I have several YouTube playlists that contain ambient music that I use when I'm working.  I want to create a non-interactive tool that will help me manage these playlists.  I'd like it to have the following capabilities:
- remove videos that are no longer available to me.  This could be because the video was deleted, or the creator has moved the video behind a paywall.
- move new videos to the top of the playlist so new stuff I've added will get played first next time.
    - The script will be run every 24 hours as a part of Digital Valet so it can assume that any video added to a playlist in the past 24 hours is new to the playlist.


## Useful stuff to know
- I have a Google API client id & secret stored in my Azure Key Vault
    - googleClientId
    - googleClientSecret
- The Azure Key Vault is: https://kvgpsecrets.vault.azure.net/
- My Azure service principal id is stored in ~/.env using the keys: GP_CLIENT_ID, GP_CLIENT_SECRET, GP_TENANT_ID, GP_SUBSCRIPTION_ID
- the list of YouTube playlist is part of 'Gather of Clouds' and can be found at: /Applications/GatherOfClouds.app/Contents/Resources/playlists.json 
    - the playlist objects are in an array and the objects have the following fields:
        - name : the name displayed in the UI
        - url : url to the YouTube playlist


## clarifications
- run unattended? emailAgent already does this (/Users/jakewatkins/source/projects/emailAgent) so we should be good to go here.
- playlist IDs?  possibly, but GatherOfClouds seems to work with them.  We'll figure it out as we go.
- Added in past 24 hours? I like your approach so we'll use it.
- sorted manually?  the playlists are sorted manually, right now I move stuff around by hand, this is going to automate it.
- Detecting 'unavailable'?  No problem, we'll do the best we can.
- API quote? we're not even going to make a dent in it.
- I like all the things you'd add, please do that.
- Language? Python cli will be fine
- Digital Valet? Yes, we'll integrate this with Digital Valet once we have it working.  So logging should read its path from a configuration file, and it should return an exit code.
- the two short ids? those are my playlists in my personal Youtube account (jake.watkins@gmail.com)
- refresh toke? yes, we can store it in the key vault, or even reuse the existing one: gmail-toke-jake-watkins-gmail-com.  Or we could store it in the local file system but the path should be a configuration item so when I deploy this we can update it.