// Every action in the activity log reads as what it was (#89).
const test = require('node:test');
const assert = require('node:assert');
const loadApp = require('./load-app');

const { describeActivity } = loadApp();

test('each action has its own words', () => {
    const words = {
        created: 'created',
        edited: 'edited',
        completed: 'completed',
        uncompleted: 'uncompleted',
        deleted: 'deleted',
        unarchived: 'unarchived',
        project_created: 'created project',
        project_deleted: 'deleted project',
        section_created: 'created section',
        section_renamed: 'renamed section',
        section_deleted: 'deleted section',
        backup_created: 'made backup',
        backup_restored: 'restored backup',
        template_exported: 'saved template',
        template_imported: 'applied template',
    };
    for (const [action, text] of Object.entries(words)) {
        assert.strictEqual(describeActivity(action).text, text, action);
    }
});

test('an action this version does not know is not called created', () => {
    assert.strictEqual(describeActivity('thing_done').text, 'thing done');
});
