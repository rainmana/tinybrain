//go:build ignore

// Copy into the historical Tinybrain v2.0 module at ff724f1.
// Run go run generate-pocketbase.go to print the fresh fixture database path.
package main

import (
	"bytes"
	"context"
	"fmt"
	"log"
	"os"
	"path/filepath"

	"github.com/pocketbase/dbx"
	"github.com/pocketbase/pocketbase/forms"
	"github.com/pocketbase/pocketbase/migrations"
	"github.com/pocketbase/pocketbase/models"
	"github.com/pocketbase/pocketbase/models/schema"
	"github.com/pocketbase/pocketbase/tools/filesystem"
	"github.com/pocketbase/pocketbase/tools/migrate"

	"tinybrain-v2/internal/database"
)

func check(err error) {
	if err != nil {
		log.Fatal(err)
	}
}

func main() {
	withFiles := len(os.Args) == 2 && os.Args[1] == "--entry-files"
	if len(os.Args) != 1 && !withFiles {
		log.Fatal("usage: generate-pocketbase [--entry-files]")
	}
	dir, err := os.MkdirTemp("", "tinybrain-v2-fixture-")
	check(err)
	client, err := database.NewSimplePocketBaseClient(filepath.Join(dir, "pb_data"))
	check(err)
	app := client.GetApp()
	runner, err := migrate.NewRunner(app.DB(), migrations.AppMigrations)
	check(err)
	_, err = runner.Up()
	check(err)
	check(client.Bootstrap(context.Background()))
	save := func(table string, fields map[string]any) string {
		c, err := app.Dao().FindCollectionByNameOrId(table)
		check(err)
		record := models.NewRecord(c)
		for k, v := range fields {
			record.Set(k, v)
		}
		check(app.Dao().SaveRecord(record))
		return record.Id
	}
	session := func(name string) string {
		return save("sessions", map[string]any{"name": name, "task_type": "general", "status": "active"})
	}
	entry := func(id, title string) string {
		return save("memory_entries", map[string]any{"session_id": id, "title": title, "content": "Local notebook fixture", "category": "note", "priority": 2, "confidence": 0.75})
	}
	link := func(a, b string) {
		save("relationships", map[string]any{"source_id": a, "target_id": b, "type": "references", "strength": 0.5})
	}
	a, b := session("Alpine journal"), session("Meadow journal")
	first, second := entry(a, "Granite"), entry(b, "Quartz")
	if withFiles {
		c, err := app.Dao().FindCollectionByNameOrId("memory_entries")
		check(err)
		for field, max := range map[string]int{"cover": 1, "pages": 3} {
			c.Schema.AddField(&schema.SchemaField{Name: field, Type: schema.FieldTypeFile, Options: &schema.FileOptions{MaxSelect: max, MaxSize: 5000000}})
		}
		check(app.Dao().SaveCollection(c))
		r, err := app.Dao().FindRecordById(c.Id, first)
		check(err)
		form := forms.NewRecordUpsert(app, r)
		for _, item := range []struct {
			field, name string
			body        []byte
		}{
			{"cover", "cover.bin", []byte{0, 255, 10}},
			{"pages", "first.bin", bytes.Repeat([]byte{0, 127, 128, 255}, 300000)},
			{"pages", "second.bin", []byte{0, 255, 10}},
		} {
			file, err := filesystem.NewFileFromBytes(item.body, item.name)
			check(err)
			check(form.AddFiles(item.field, file))
		}
		check(form.Submit())
	} else {
		entry("absentsession01", "Loose leaf")
	}
	link(first, second)
	link(first, "absententry0001")
	save("context_snapshots", map[string]any{"session_id": a, "name": "Index", "context_data": map[string]any{"pages": 2}})
	save("task_progress", map[string]any{"session_id": b, "task_name": "Catalogue", "stage": "review", "status": "open", "progress_percentage": 10})
	// The fresh PocketBase setup includes disposable token secrets in its settings.
	// VACUUM INTO copies only live pages after those settings have been removed.
	_, err = app.DB().NewQuery("DELETE FROM _params").Execute()
	check(err)
	_, err = app.DB().NewQuery("VACUUM INTO {:dest}").Bind(dbx.Params{"dest": filepath.Join(dir, "fixture.db")}).Execute()
	check(err)
	check(app.ResetBootstrapState())
	fmt.Println(filepath.Join(dir, "fixture.db"))
}
