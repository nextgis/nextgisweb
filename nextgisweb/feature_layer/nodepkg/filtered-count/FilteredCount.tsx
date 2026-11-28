import { observer } from "mobx-react-lite";
import { useMemo } from "react";

import { ActionToolbarButton } from "@nextgisweb/gui/action-toolbar";
import { useRouteGet } from "@nextgisweb/pyramid/hook/useRouteGet";
import { gettext, gettextf } from "@nextgisweb/pyramid/i18n";

import type { FeatureGridStore } from "../feature-grid/FeatureGridStore";

import TagIcon from "@nextgisweb/icon/material/tag";

const msgFeatureCount = gettext("Feature count");

const buildCountQuery = (
  queryParams: FeatureGridStore["queryParams"],
  filterExpression?: FeatureGridStore["filterExpression"]
) => {
  const query: {
    filter?: string;
    like?: string;
    ilike?: string;
    intersects?: string;
  } = {};

  if (filterExpression) {
    query.filter = filterExpression;
  }

  if (queryParams) {
    if (queryParams.like) query.like = queryParams.like;
    if (queryParams.ilike) query.ilike = queryParams.ilike;
    if (queryParams.intersects) query.intersects = queryParams.intersects;
    if (queryParams.filter) query.filter = queryParams.filter;
  }

  return Object.keys(query).length > 0 ? query : undefined;
};

interface FilteredCountProps {
  store: FeatureGridStore;
  showLabel?: boolean;
}

interface FilteredCountExpandedProps extends FilteredCountProps {
  handleToggle: () => void;
}

const FilteredCountExpanded = observer(
  ({ store, handleToggle, showLabel }: FilteredCountExpandedProps) => {
    const { id, queryParams, size, version } = store;

    const countQuery = useMemo(() => {
      return buildCountQuery(queryParams);
    }, [queryParams]);

    const options = useMemo(() => {
      return countQuery ? { query: countQuery, version } : { version };
    }, [countQuery, version]);

    const { data: countData } = useRouteGet(
      "feature_layer.feature.count",
      { id },
      options,
      false
    );

    let displayText = undefined;
    if (countData) {
      const { total_count, filtered_count } = countData;
      displayText =
        filtered_count !== undefined
          ? gettextf("{filtered_count} of {total_count}")({
              filtered_count,
              total_count,
            })
          : `${total_count}`;
    }
    const tooltipText = displayText || msgFeatureCount;

    return (
      <ActionToolbarButton
        title={tooltipText}
        size={size}
        icon={<TagIcon />}
        onClick={handleToggle}
      >
        {displayText ?? (showLabel && msgFeatureCount)}
      </ActionToolbarButton>
    );
  }
);

FilteredCountExpanded.displayName = "FilteredCountExpanded";

const FilteredCount = observer(({ store, showLabel }: FilteredCountProps) => {
  const { size, showGridAggregation: expanded } = store;

  const handleToggle = () => {
    store.setShowGridAggregation(!expanded);
  };

  if (!expanded) {
    return (
      <ActionToolbarButton
        title={msgFeatureCount}
        size={size}
        icon={<TagIcon />}
        onClick={handleToggle}
      >
        {showLabel && msgFeatureCount}
      </ActionToolbarButton>
    );
  }

  return (
    <FilteredCountExpanded
      store={store}
      handleToggle={handleToggle}
      showLabel={showLabel}
    />
  );
});

FilteredCount.displayName = "FilteredCount";

export default FilteredCount;
