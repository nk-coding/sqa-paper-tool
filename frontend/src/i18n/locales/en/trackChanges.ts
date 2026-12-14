export default {
    label: "Tracked change",
    toggle: {
        label: "Track changes",
        on: "Tracking",
        turnOn: "Track changes: your typing becomes suggestions an editor accepts or rejects",
        turnOff: "Stop tracking: your typing changes the text directly",
        forced: {
            project: "Everyone tracks changes in this project (project settings)",
            role: "As a commenter you always type tracked changes",
        },
    },
    all: {
        title: "Accept or reject all",
        thisFile: "This file ({n})",
        project: "Whole project ({n})",
        accept: "Accept all",
        reject: "Reject all",
        acceptOf: "Accept all of this author",
        rejectOf: "Reject all of this author",
        stale: "{n} change had a changed text and stayed (stale) | {n} changes had a changed text and stayed (stale)",
    },
    settings: {
        everyone: "Track changes for everyone",
        everyoneHint: "Typing becomes suggestions; editors accept them",
    },
};
